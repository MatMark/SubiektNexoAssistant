# Subiekt Nexo Assistant

> **[Licencja wyłącznie do celów rekrutacyjnych](LICENSE)**
> Projekt można przeglądać, uruchamiać i testować wyłącznie w celu oceny
> kandydatury autora. Wdrożenie produkcyjne, dalsze rozpowszechnianie
> i wykorzystanie kodu w innych projektach wymagają odrębnej zgody autora.

**[Szybki start z Docker Compose](QUICKSTART.md)** zawiera polecenia pierwszej
instalacji i codziennego uruchamiania Vue, API, modelu oraz usług MCP.

Asystent odpowiada po polsku na pytania o dane Subiekta nexo i dokumentację InsERT.
Duży model językowy (**LLM**, *Large Language Model*) rozpoznaje intencję użytkownika
i dobiera narzędzia. FastAPI wywołuje je przez **MCP** (*Model Context Protocol*).

Raporty ERP powstają bezpośrednio z danych odczytanych z Microsoft SQL Server.
Przy pytaniach o dokumentację asystent wyszukuje fragmenty i na ich podstawie
[generuje odpowiedź (RAG)](#jak-działa-rag). Model ma dostęp wyłącznie do odczytu.
Po zatwierdzeniu przez operatora adapter C# może zmienić nazwę produktu przez
Sferę na Windows. Domyślnie zapisy są wyłączone.

## Zrzuty ekranu

Kliknij zrzut, aby zobaczyć go w pełnym rozmiarze. Widoki pochodzą z aplikacji Vue
z przykładowymi odpowiedziami API. Zapis przez Sferę jest symulowany.

| Nowa rozmowa | Niskie stany magazynowe |
| --- | --- |
| [![Ekran startowy z historią rozmów, wyborem źródła i przykładowymi pytaniami](frontend/screenshots/start.png)](frontend/screenshots/start.png) | [![Trzy produkty w magazynie MAG z dostępnością poniżej 50 sztuk](frontend/screenshots/magazyn.png)](frontend/screenshots/magazyn.png) |
| Wybierz źródło danych lub zacznij od gotowego pytania. | Rozwiń tabelę, żeby sprawdzić magazyn, próg i ilości dla poszczególnych produktów. |
| **Obroty za miesiąc** | **Wyszukiwanie w dokumentacji** |
| [![Raport w trybie ciemnym z obrotami netto i brutto za marzec 2026 oraz liczbą dokumentów](frontend/screenshots/obroty.png)](frontend/screenshots/obroty.png) | [![Odpowiedź o długości symbolu waluty z rozwiniętym opisem tabeli Waluty](frontend/screenshots/dokumentacja.png)](frontend/screenshots/dokumentacja.png) |
| Sprawdź okres, liczbę dokumentów i kwoty w walucie sprzedaży. | Porównaj odpowiedź z fragmentem dokumentacji, na którym się opiera. |
| **Zmiana nazwy produktu** | **Wynik operacji w czacie** |
| [![Formularz z proponowaną nazwą produktu KUB01 i przyciskiem Pokaż podgląd](frontend/screenshots/podglad.png)](frontend/screenshots/podglad.png) | [![Czat potwierdza przyjęcie zlecenia dla KUB01, a następnie zapis nowej nazwy w nexo](frontend/screenshots/potwierdzenie.png)](frontend/screenshots/potwierdzenie.png) |
| Sprawdź nazwę z polecenia. Przed zapisem operator osobno zatwierdza zmianę w podglądzie. | Czat pokazuje przyjęcie zlecenia, a po odpowiedzi adaptera wyświetla wynik. |

## Jak działa system

W typowej instalacji Docker Compose uruchamia FastAPI z interfejsem Vue, oba serwery
MCP, lokalny LLM i PostgreSQL z pgvector. SQL Server z bazą nexo działa poza Compose. Strzałki
wskazują, kto inicjuje połączenie. Linie przerywane oznaczają opcjonalne ścieżki.

```mermaid
flowchart TB
    UI["Przeglądarka · Vue 3"]
    subgraph compose["Docker Compose"]
        Vite["frontend · Vite"]
        API["api · FastAPI<br/>autoryzacja i klient MCP"]
        State[("SQLite<br/>historia, audyt, zlecenia")]
        LLM["llm · Ollama<br/>Qwen3 (LLM)"]
        ERP["erp · MCP ERP"]
        KB["knowledge<br/>MCP Knowledge"]
        Import["index · importer<br/>podział tekstu i wektory E5"]
        PG[("db · PostgreSQL<br/>pgvector i tekst")]
    end
    Docs["Pliki SDK i instrukcje<br/>data/docs"]
    Worker["Windows · adapter C#"]
    SDK["Sfera · InsERT nexo"]
    SQL[("Microsoft SQL Server<br/>baza Subiekta nexo")]

    UI -->|HTTP 18080| API
    UI -.->|profil dev · 5173| Vite
    Vite -.->|proxy HTTP| API
    API -->|historia i stan| State
    API -->|Chat Completions| LLM
    API -->|MCP HTTP| ERP
    API -->|MCP HTTP| KB
    ERP -->|ODBC · SELECT| SQL
    KB -->|hybrydowe IR| PG
    Import -->|odczyt plików| Docs
    Import -->|budowa indeksu| PG
    Worker -.->|pobranie zlecenia i wynik| API
    Worker -.->|SDK| SDK
    SDK -.->|zatwierdzony zapis| SQL
```

### Od pytania do odpowiedzi

Wpisanie samego symbolu z literami i cyframi (np. `PEFLEUR15`) uruchamia bezpośrednio
odczyt `products` przez MCP ERP. FastAPI pokazuje nazwę i ceny z kartoteki.
Tak samo działa rozpoznane polecenie zmiany nazwy lub dopytanie o cenę jednego
produktu. Przy pozostałych pytaniach asystent korzysta z LLM.

1. Vue wysyła pytanie, źródło i opcjonalny identyfikator rozmowy do `POST /api/chat`.
   FastAPI sprawdza token, odczytuje do trzech poprzednich tur z SQLite i pobiera
   z MCP katalog narzędzi dostępnych dla tej roli i źródła.
2. W ramach przetwarzania języka naturalnego (**NLP**, *Natural Language Processing*)
   LLM interpretuje pytanie i kontekst rozmowy. Dla pytania „Które produkty
   w magazynie MAG mają mniej niż 50 sztuk?” może zaproponować wywołanie
   narzędzia `stock` z parametrami `warehouse=MAG` i `below=50`.
3. FastAPI sprawdza nazwy i argumenty maksymalnie trzech wywołań, a następnie
   wysyła je do odpowiednich serwerów MCP. Jeśli LLM zwróci sam tekst zamiast
   wywołania narzędzia, aplikacja poprosi o szczegóły.
4. Sposób przygotowania odpowiedzi zależy od źródła.
   - **Dane firmy.** MCP ERP wykonuje ustalony, parametryzowany odczyt SQL.
     Dla wszystkich sześciu narzędzi backend formatuje wyniki bezpośrednio z wierszy MCP.
     W tabeli pod odpowiedzią można sprawdzić dane i zastosowane filtry.
   - **Dokumentacja.** Asystent stosuje **RAG** (*Retrieval-Augmented Generation*),
     czyli generowanie odpowiedzi na podstawie wyszukanych fragmentów dokumentacji.
     [Przykład poniżej](#jak-działa-rag) pokazuje oba etapy.
   - **Oba źródła w jednej odpowiedzi.** Aplikacja pokazuje raport ERP i osobno
     fragmenty dokumentacji.
5. FastAPI zapisuje udaną turę z wynikami narzędzi w SQLite. Vue wyświetla
   odpowiedź, tabele i fragmenty źródeł. Audyt rejestruje również błędy.
   Lista rozmów, wyszukiwanie tytułów i usuwanie historii działają bez modelu i MCP.

### Jak działa RAG

Gdy pytasz „Jaką długość ma symbol waluty według dokumentacji nexo?”,
asystent wykonuje dwa kroki.

1. **IR** (*Information Retrieval*) to wyszukiwanie informacji. Narzędzie
   `search_docs` serwera MCP Knowledge łączy dopasowanie słów z podobieństwem
   wektorów E5. W tym przykładzie zwraca m.in. opis pola `Symbol` z sekcji
   `Waluty` wraz z nazwą pliku i identyfikatorem sekcji.
2. Do sformułowania odpowiedzi asystent wykorzystuje generatywną sztuczną
   inteligencję (**GenAI**, *Generative AI*). FastAPI przekazuje pytanie i znalezione
   fragmenty do LLM. Na ich podstawie model odpowiada „Symbol waluty ma 3 znaki”.
   Jeśli wyszukiwarka nie zwróci żadnych fragmentów, aplikacja pomija generowanie
   i prosi o doprecyzowanie.

W czacie możesz [rozwinąć fragment dokumentacji](frontend/screenshots/dokumentacja.png)
i porównać odpowiedź z opisem pola.

### Jak sprawdzić odpowiedź

| Sytuacja | Zachowanie aplikacji |
| --- | --- |
| Brak wywołania narzędzia | Prośba o doprecyzowanie. Tekst modelu nie trafia do odpowiedzi ani historii. |
| Pusty wynik | Komunikat o braku pasujących pozycji dla podanych filtrów. |
| Brak pola w danych | Backend wyświetla dostępne wartości. Przy pytaniu o kategorię produktu sygnalizuje, że odczyt jej nie zawiera. |
| Ponowne pytanie o cenę | Backend ponownie pobiera dane. Wcześniejsza cena pozostaje w historii poprzedniej tury. |
| Awaria MCP lub nieprawidłowe wywołanie | Błąd żądania i wpis w audycie. Aplikacja nie uzupełnia wyniku z pamięci modelu. |
| Dokumentacja bez pasujących fragmentów | Komunikat o braku wyników bez generowania odpowiedzi. |

Model nadal może wybrać błędny filtr, okres lub narzędzie. Sprawdź parametry
w tabeli, zwłaszcza daty, walutę i magazyn. Gdy potrzebujesz wyłącznie danych
firmowych, wybierz **Subiekt nexo**. W trybie **Wszystkie źródła** backend
rozpoznaje pytania o dokumentację m.in. po słowach „SDK” i „dokumentacja”.
Jeśli pytanie zostanie błędnie rozpoznane, wybierz **Dokumentacja**.
Wygenerowaną odpowiedź RAG porównaj z widocznymi fragmentami źródeł.

### Zmiana nazwy produktu

Użytkownik z tokenem operatora uruchamia tę operację przyciskiem w tabeli produktów.
Adapter Windows sam pobiera zatwierdzone zlecenia. Model nie otrzymuje narzędzia zapisu
ani danych logowania do Sfery.

```mermaid
sequenceDiagram
    actor User as Operator w Vue
    participant API as FastAPI
    participant ERP as MCP ERP
    participant DB as SQLite
    participant C as Adapter .NET
    participant S as Sfera
    User->>API: Wybór produktu i nowej nazwy
    API->>ERP: product_snapshot
    ERP-->>API: Baza, symbol, nazwa i wersja z SQL
    API->>DB: Zapis podglądu i zdarzenia
    API-->>User: Podgląd do potwierdzenia
    alt Anulowanie
        User->>API: Anuluj
        API->>DB: Zamknięcie zlecenia
    else Zatwierdzenie
        User->>API: Zatwierdź zapis
        API->>DB: Zgoda na wykonanie
        C->>API: Pobierz zlecenie dla wskazanej bazy
        API->>DB: Jednorazowe przydzielenie zlecenia
        API-->>C: Zlecenie z wersją rekordu
        C->>S: Logowanie i odczyt produktu
        opt Zgodna wersja, dane i ważny termin
            C->>S: Ustaw nazwę i wywołaj Zapisz()
        end
        C->>API: Wynik operacji
        API->>DB: Aktualizacja stanu i audytu
        User->>API: Sprawdź stan
        API-->>User: Wynik lub informacja o braku potwierdzenia
    end
```

Przy braku wyniku sprawdź kartotekę w nexo. Szczegóły opisuje
[procedura zapisu przez Sferę](#zmiana-nazwy-produktu-przez-sferę).

### Połączenia i porty

| Klient | Adres docelowy w typowej instalacji | Zastosowanie |
| --- | --- | --- |
| Przeglądarka | `127.0.0.1:18080` → `api:8000` | Gotowe Vue, `/api/*` i `/health` |
| Przeglądarka w profilu `dev` | `127.0.0.1:5173` → `frontend:5173` | Vite przekazuje `/api` i `/health` do `api:8000` |
| FastAPI | `http://llm:11434/v1` | Lokalny model w profilu `local` lub inny adres z `LLM_BASE_URL` |
| Klient MCP w FastAPI | `http://erp:8000/mcp`, `http://knowledge:8000/mcp` | Odczyty biznesowe i wyszukiwanie dokumentacji |
| MCP ERP | `host.docker.internal` i port z `ERP_ODBC` | Odczyt nexo z SQL Server na hoście |
| MCP Knowledge i importer | `db:5432` | Baza `nexo` w PostgreSQL, osobne konta do odczytu i importu |
| Adapter Windows | `127.0.0.1:18080/api/sfera/*` | Pobieranie i rozliczanie zleceń z tokenem adaptera |
| Adapter przez SDK | `SFERA_SERVER` i `SFERA_DATABASE` | Logowanie Windows do SQL i operatora do nexo |

W [wariancie z logowaniem Windows](#wariant-z-logowaniem-windows-do-sql-server)
FastAPI uruchamia MCP ERP jako proces przez stdio. Z hosta łączy się z Ollamą na
`127.0.0.1:11435` i z MCP Knowledge na `127.0.0.1:18081`.

### Gdzie szukać kodu

| Katalog | Zawartość |
| --- | --- |
| [assistant](assistant/README.md) | FastAPI, model, MCP, historia, zlecenia i indeksowanie |
| [frontend](frontend/README.md) | Vue, [kod aplikacji](frontend/src/README.md), [grafiki](frontend/public/README.md) i [testy przeglądarkowe](frontend/tests/README.md) |
| [sfera](sfera/README.md) | Adapter Windows i integracja z SDK InsERT |
| [scripts](scripts/README.md) | Konfiguracja środowiska, konta SQL, modelu E5 i adaptera |
| [tests](tests/README.md) | Testy Pythona i odczyty kontrolne z bazy demo |
| [evaluation](evaluation/README.md) | Pytania wzorcowe, testy odpowiedzi ERP i ocena wyszukiwania informacji (IR) |

## Konfiguracja lokalna

W katalogu repozytorium wykonaj `python scripts/init_env.py`. Skrypt utworzy
`data/docs` i wygeneruje w lokalnym `.env` dwa hasła do PostgreSQL, dwa tokeny
użytkowników API i osobny token adaptera Sfery.
Przy kolejnych uruchomieniach dopisze brakujące pola z `.env.example` i uzupełni
puste hasła oraz tokeny techniczne. Zachowa istniejące wartości, również własne ustawienia
modelu, `SFERA_WRITES` i `ERP_ODBC`. Lokalna Ollama nie wymaga `LLM_API_KEY`.
Nie usuwaj haseł przy zachowaniu wolumenu PostgreSQL.
Pliki `.env`, dokumenty i biblioteki SDK pozostają poza Git i kontekstem budowania obrazów.

## Uruchomienie asystenta

Najpierw skonfiguruj odczyt ERP i jednorazowy import dokumentacji według sekcji poniżej.
Do samej dokumentacji wystarczą puste `ERP_ODBC` i token `DOCS_TOKEN`.

### Vue i FastAPI w Dockerze

Wariant zalecany również na Windows z Docker Desktop i loginem SQL takim jak
`subiekt_nexo_assistant_ro`. Wystarczy `compose.yaml`. Docker buduje Vue w etapie
Node.js 22 i kopiuje gotowe pliki do obrazu `api`. FastAPI udostępnia je pod
adresem `/`. Lokalna instalacja Node.js jest opcjonalna.

```powershell
docker compose up -d --wait llm
docker compose exec -T llm ollama pull qwen3:4b-instruct
docker compose --profile local up -d --build --wait
```

Wolumen `models` przechowuje wagi między uruchomieniami. Profil `local` uruchamia
[Ollamę](https://docs.ollama.com/docker) z [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct).
Otwórz [Asystenta nexo](http://127.0.0.1:18080). Strona i API korzystają z jednego
portu udostępnionego wyłącznie na lokalnym komputerze.
Przy użyciu innego dostawcy zgodnego z [Chat Completions z narzędziami](https://docs.ollama.com/api/openai-compatibility)
ustaw `LLM_BASE_URL` z końcówką `/v1`, `LLM_MODEL` i opcjonalnie `LLM_API_KEY`,
po czym uruchom `docker compose up -d --build --wait api`.
Zmiana dostawcy przekazuje mu pytania, kontekst do trzech poprzednich tur
(pytania, nazwy i parametry wywołań oraz jednoznacznie ustalony symbol produktu)
i fragmenty dokumentacji przy generowaniu odpowiedzi RAG. Dane klienta mogą
wystąpić w pytaniach lub filtrach. Pełne wyniki ERP i tekst poprzednich
odpowiedzi pozostają po stronie aplikacji.
Używaj zewnętrznego API tylko po uzyskaniu zgody na taki przepływ danych.

### Wariant z logowaniem Windows do SQL Server

Plik `compose.windows.yaml` jest dodatkiem do `compose.yaml` dla tego wariantu
i testu `evaluation.erp`. Wybierz go, gdy do SQL Server chcesz zalogować się
bieżącym kontem Windows (`Trusted_Connection=yes`).

Przy zintegrowanym logowaniu uruchom FastAPI na hoście Windows. Serwer ERP startuje
jako lokalny proces MCP przez stdio. Model, PostgreSQL i MCP Knowledge pozostają
w Dockerze. W tym wariancie `assistant.windows` zawsze wybiera lokalny model.
Plik `compose.windows.yaml` udostępnia model i MCP Knowledge na adresie zwrotnym
na portach 11435 i 18081. Usługi te nie wymagają tokenu API, więc wariant jest
przeznaczony dla lokalnej stacji z zaufanymi użytkownikami.

```powershell
docker compose --profile dev stop frontend api erp
docker compose -f compose.yaml -f compose.windows.yaml up -d --build --wait knowledge llm
docker compose exec -T llm ollama pull qwen3:4b-instruct
docker build --target frontend-dist --output type=local,dest=./frontend/dist .
$env:ERP_ODBC='Driver={ODBC Driver 18 for SQL Server};Server=.\INSERTNEXO;Database=Nexo_Demo_2;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;ApplicationIntent=ReadOnly'
uv run --frozen python -m assistant.windows
```

Docker eksportuje gotowy interfejs do `frontend/dist`, skąd serwuje go FastAPI
na Windows. Po zmianie Vue ponów eksport. Ten przykład ufa certyfikatowi lokalnej instancji demonstracyjnej. Logowanie
Windows wykorzystuje uprawnienia bieżącego konta. Dla danych firmowych ogranicz je
do odczytu i użyj zaufanego certyfikatu serwera.

Żeby wrócić do wariantu kontenerowego, zatrzymaj FastAPI klawiszami Ctrl+C,
otwórz nową sesję PowerShell, aby korzystać z `ERP_ODBC` z pliku `.env`,
i wykonaj `docker compose --profile local up -d --build --wait`. Compose odtworzy
`llm` i `knowledge` bez dodatkowych portów.

## Interfejs Vue

1. Na stronie [127.0.0.1:18080](http://127.0.0.1:18080) wybierz **Zaloguj się**.
   Na telefonie otwórz panel przyciskiem w lewym górnym rogu.
2. Wklej samą wartość `API_TOKEN` lub `DOCS_TOKEN` z lokalnego pliku `.env`.
   Odświeżenie strony wymaga ponownego logowania. Nie wpisuj tokenu w polu pytania.
3. Wpisz pytanie lub wybierz przykład. Pod polem tekstowym możesz ograniczyć
   wyszukiwanie do Subiekta lub dokumentacji. Enter wysyła pytanie, Shift + Enter
   wstawia nowy wiersz. Przykładowe symbole, progi i daty odpowiadają bazie demo.
4. Kliknij nazwę zestawienia albo źródła pod odpowiedzią, aby sprawdzić tabelę ERP
   lub treść znalezionego fragmentu. Ctrl + K wyszukuje po tytule w ostatnich rozmowach.
5. Aby usunąć rozmowę, kliknij kosz obok jej tytułu w **Ostatnich rozmowach**.
   Sprawdź tytuł i wybierz **Usuń rozmowę**. Usunięcie dotyczy wszystkich osób
   korzystających z tego samego tokenu i nie można go cofnąć.

Zielony wskaźnik API potwierdza dostęp do FastAPI. Dostęp do SQL Server, indeksu
i modelu jest weryfikowany dopiero przy wykonywaniu odpowiednich operacji.

### Praca nad frontendem

Do edycji Vue uruchom opcjonalną usługę `frontend` z Vite w Dockerze.

```powershell
docker compose --profile local --profile dev up -d --build --wait
```

Otwórz [widok deweloperski](http://127.0.0.1:5173). Vite odświeża stronę po
zmianach w `frontend/src`, a żądania `/api` i `/health` przekazuje do `api:8000`.
Na porcie 18080 pozostaje wersja z ostatniej kompilacji obrazu `api`.
Po zmianie zależności ponów polecenie z `--build`. Aby wyłączyć tylko Vite,
wykonaj `docker compose --profile dev stop frontend`.

Do pracy bez kontenera Vite użyj Node.js 20 lub 22 i npm.
Do testów potrzebny jest Chrome. W katalogu `frontend` wykonaj
`npm ci`, `npm run build` i `npm test`. Testy Playwright uruchamiają podgląd
na porcie 14173 i podstawiają odpowiedzi API, dzięki czemu nie wymagają SQL ani modelu.
Przy działającym backendzie `npm run dev` uruchamia Vite z przekazywaniem żądań
`/api` i `/health` do portu 18080. Polecenie `npm run format` formatuje źródła.

## API rozmowy

`GET /health` sprawdza działanie procesu. Wywołania `/api/*` wymagają nagłówka
`Authorization: Bearer <token>`. `API_TOKEN` identyfikuje operatora z dostępem do
ERP, dokumentacji i audytu. `DOCS_TOKEN` pozwala rozmawiać o dokumentacji.
To dwa konta techniczne. Osoby używające tego samego tokenu widzą wspólną historię.
Zmiana tokenu odcina dostęp do jego wcześniejszych rozmów.

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `GET /api/me` | Rola bieżącego tokenu |
| `POST /api/chat` | Pytanie oraz opcjonalny identyfikator kontynuowanej rozmowy |
| `GET /api/conversations` | Do 100 ostatnich rozmów właściciela tokenu |
| `GET /api/conversations/{id}` | Do 100 ostatnich tur wybranej rozmowy |
| `DELETE /api/conversations/{id}` | Usunięcie całej rozmowy właściciela tokenu. Zwraca 204 lub 404 dla obcej albo nieistniejącej rozmowy. |
| `GET /api/audit` | Ostatnie 100 zdarzeń czatu i zmian, rola, wynik i nazwy operacji |

Przykładowe wywołanie z PowerShell po uruchomieniu usług i zaindeksowaniu SDK

```powershell
$token = (Get-Content .env | Where-Object { $_ -like 'DOCS_TOKEN=*' }) -replace '^DOCS_TOKEN=', ''
$headers = @{ Authorization = "Bearer $token" }
$body = @{ question = 'Jaką długość ma symbol waluty według dokumentacji nexo?' } | ConvertTo-Json
$result = Invoke-RestMethod -Uri http://127.0.0.1:18080/api/chat -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
$result.answer
```

Do kolejnego pytania dodaj `conversation_id` z odpowiedzi. Opcjonalne pole
`source` przyjmuje `auto` (domyślnie), `erp` lub `knowledge` i ogranicza narzędzia
dostępne w danej turze. Wybór źródła nie rozszerza uprawnień tokenu i nie usuwa
kontekstu wcześniejszych tur. Pole `evidence` zawiera
narzędzia, argumenty i źródłowe wyniki. Pusta lista oznacza odpowiedź bez pobrania źródeł.
Backend dopuszcza do trzech wywołań w jednej turze, sprawdza ich nazwy, uprawnienia
i schematy argumentów. [Reguły prezentacji wyników](#jak-sprawdzić-odpowiedź)
obowiązują także przy kontynuowaniu wcześniejszej rozmowy.
Historia z wynikami MCP pozostaje w niezaszyfrowanej bazie
SQLite w wolumenie `history` lub w `local/chat.sqlite` na Windows. Ogranicz dostęp do tych plików.
Usunięcie rozmowy kasuje wszystkie jej pytania, odpowiedzi i zapisane wyniki MCP z historii.
Dziennik zachowuje zdarzenia bez treści rozmowy, w tym wpis `deleted`.
Operacja nie zmienia danych Subiekta, zleceń Sfery ani indeksu dokumentacji.

## Zmiana nazwy produktu przez Sferę

Zapis wymaga lokalnego adaptera Windows x64, SDK nexo zgodnego z wersją bazy,
.NET 8 Desktop Runtime i uprawnionego operatora nexo z dostępem do Sfery.
Adapter łączy się z SQL Server kontem Windows, a z nexo jako wskazany operator.
Login i hasło operatora odczytuje lokalny skrypt startowy adaptera. W obu wariantach wdrożenia adapter komunikuje się
z FastAPI przez `127.0.0.1:18080` i nie otwiera własnego portu.

### Dane logowania operatora nexo

W lokalnym `.env` możesz uzupełnić dwa opcjonalne pola.

```dotenv
SFERA_OPERATOR=
SFERA_PASSWORD=
```

Najlepiej zostaw hasło puste. Przy starcie adapter zapyta w konsoli o brakujący login
i hasło. Wpisane w konsoli wartości nie są zapisywane do pliku. Jeśli potrzebujesz
automatycznego startu, uzupełnij oba pola. Hasło w `.env` jest jawne. Ogranicz dostęp
do tego pliku i nie udostępniaj jego treści. Wartości ze spacjami lub znakiem `#`
ujmij w pojedyncze cudzysłowy. Po zmianie danych uruchom ponownie adapter.

Skrypt przekazuje login i hasło w środowisku procesu C# na Windows. Dane te nie są
przekazywane do kontenerów, przeglądarki ani modelu. `SFERA_TOKEN` uwierzytelnia
adapter w FastAPI, a `API_TOKEN` służy do logowania w Vue. Osoby zatwierdzające
zlecenia korzystają z uprawnień operatora aktualnie uruchomionego adaptera.

### Kompilacja i sprawdzenie bez zapisu

Uruchom w PowerShell z katalogu repozytorium. Dostosuj ścieżkę do własnego SDK.

```powershell
$env:NEXO_SDK = "$HOME\Downloads\nexoSDK_59.2.1.9164"
dotnet build sfera/SferaAdapter.csproj -c Release
& .\sfera\bin\Release\net8.0-windows10.0.17763.0\win-x64\SferaAdapter.exe --check
```

Test `--check` ładuje biblioteki SDK, kompiluje metodę operacji przez JIT i sprawdza
walidację na sztucznym zleceniu. Nie loguje się do nexo. Na SDK 59.2.1.9164 kompilacja
zakończyła się z ostrzeżeniem MSB3277 o wersjach `mscorlib` w zależnościach biblioteki
C1.WPF. Test lokalny przeszedł. Logowanie operatora i rzeczywisty zapis w nexo
pozostają do sprawdzenia na kopii testowej z odpowiednimi uprawnieniami.

### Włączenie zapisu

1. Uruchom ponownie `python scripts/init_env.py`, jeśli konfiguracja pochodzi ze starszej
   wersji projektu. Zachowaj osobny losowy `SFERA_TOKEN`. Nie używaj go do logowania w Vue.
2. Na docelowej kopii testowej odczytaj wartości następującym zapytaniem administratora.

   ```sql
   SELECT CONVERT(nvarchar(128), SERVERPROPERTY('ServerName')) AS SFERA_SERVER,
          DB_NAME() AS SFERA_DATABASE
   ```

3. Wpisz dokładne wyniki do `.env` jako `SFERA_SERVER` i `SFERA_DATABASE`.
   Serwer musi być osiągalny po tej nazwie z Windows. Ustaw `SFERA_WRITES=1`.
   Konto odczytu wskazane w `ERP_ODBC` nadal potrzebuje jedynie uprawnień SELECT.
4. Sprawdź, czy zmienna `$env:SFERA_WRITES` w PowerShell nie nadpisuje ustawienia z pliku.
   Odtwórz kontenery poleceniem `docker compose --profile local up -d --build --wait`
   lub zrestartuj backend Windows. Do uruchomienia adaptera możesz podać `NEXO_SDK`
   w lokalnym `.env` lub w PowerShell. Kompilacja wymaga zmiennej w PowerShell.
   W osobnym terminalu Windows uruchom `uv run --frozen python scripts/run_sfera.py`
   przy zaufanym lokalnym API. Uzupełnij brakujące dane operatora w terminalu i pozostaw go
   otwartego. Odśwież stronę i zaloguj się ponownie tokenem `API_TOKEN`.
5. Wyszukaj produkt, rozwiń tabelę **Asortyment**, wybierz **Zmień nazwę** i **Pokaż podgląd**.
   Porównaj bazę, symbol, identyfikator oraz obie nazwy. **Anuluj** zamyka zlecenie.
   **Zatwierdź zapis** przekazuje je do wykonania. Zamknięcie okna po potwierdzeniu
   nie odwołuje operacji. Po zmianie sprawdź wynik w dzienniku i wyszukaj produkt ponownie.

Do wyłączenia zatrzymaj adapter, ustaw `SFERA_WRITES=0` i odtwórz proces API.
Token operatora jest wspólny dla wszystkich jego posiadaczy. Włączenie zapisu
daje każdemu z nich prawo do zatwierdzania tej operacji.

### Propozycja nazwy z czatu

Wybierz **Wszystkie źródła** lub **Subiekt nexo**. Wpisz
`Zmień nazwę produktu PEFLEUR15 na "Pefleur 15 test"`. Możesz też najpierw podać
`PEFLEUR15`, a w kolejnej wiadomości napisać `Zmień jego nazwę na "Pefleur 15 test"`.
Przy odwołaniu do poprzedniego produktu potrzebny jest jednoznaczny wynik.

Backend ponownie sprawdza symbol w ERP. Przy dokładnym dopasowaniu przycisk
**Zmień nazwę** w tabeli pod odpowiedzią otwiera formularz z proponowaną nazwą.
Sama wiadomość nie tworzy zlecenia. Wybierz **Pokaż podgląd** i sprawdź obie nazwy.
Jeżeli widzisz ostrzeżenie o braku kontaktu z adapterem, uruchom go i wybierz
**Sprawdź ponownie**. Aplikacja sprawdza, czy adapter w ostatnich 15 sekundach pytał
API o zlecenia dla właściwej bazy. Logowanie w nexo następuje dopiero przy realizacji.

### Przebieg i ograniczenia

- `POST /api/renames` porównuje wynik z tabeli z bieżącym odczytem MCP
  `product_snapshot`. Ten odczyt nie jest udostępniany LLM. Podgląd jest ważny 5 minut.
- `POST /api/renames/{id}/decision` przyjmuje wyłącznie pole logiczne `approve`.
  Podglądu nie można zmienić w trakcie zatwierdzania. Do sprawdzenia wyniku służy
  `GET /api/renames/{id}`.
- Adapter ma 60 sekund na jednorazowe pobranie zatwierdzonego zlecenia przez
  `POST /api/sfera/claim`. Następnie ma 180 sekund na rozpoczęcie zapisu. Sprawdza
  cel, identyfikator, symbol, poprzednią nazwę i wersję rekordu przed `Zapisz()`.
  Przekazuje wynik przez `POST /api/sfera/{id}/result`.
- Zlecenia wraz z nazwami i stanem pozostają w tej samej lokalnej bazie SQLite
  co historia rozmów. Audyt zawiera identyfikator operacji i etapy wykonania.
  Brak potwierdzenia po pobraniu zlecenia oznacza stan `unknown`. Nie ma automatycznego
  ponawiania. Sprawdź kartotekę w nexo przed kolejną próbą.

## Konto SQL do odczytu z Dockera

Na Windows możesz jednorazowo utworzyć login i użytkownika `subiekt_nexo_assistant_ro`
dla lokalnej bazy demonstracyjnej. Potrzebujesz ODBC Driver 18, uv, włączonego
logowania SQL Server oraz konta Windows z uprawnieniami do utworzenia loginu,
użytkownika i zarządzania jego uprawnieniami. Sprawdź bieżący port TCP instancji
np. w SQL Server Configuration Manager. Poniższy przykład używa portu kopii demo.

```powershell
python scripts/init_env.py
uv run --frozen python -m scripts.setup_erp_reader --database Nexo_Demo_2 --port 50659 --trust-local-certificate
docker compose up -d --wait --no-deps erp
```

Opcja `--trust-local-certificate` pomija weryfikację certyfikatu przy połączeniu
administratora i konta ERP. Używaj jej wyłącznie w lokalnym demo. Skrypt łączy się
z `localhost` kontem Windows, generuje losowe hasło dla loginu SQL i zapisuje
gotowy `ERP_ODBC` dla `host.docker.internal` w lokalnym `.env`. Chronić należy
zarówno ten plik, jak i dostęp do Dockera. Jeśli port dynamiczny zmieni się po restarcie,
zmień port w `ERP_ODBC` i odtwórz sam kontener `erp` ostatnim poleceniem.

Skrypt zatrzymuje się przy istniejącym koncie lub własnym wpisie `ERP_ODBC`.
Akceptuje pustą wartość i przykładowy wpis z hasłem `UZUPELNIJ` lub `TWOJE_HASLO`.
Przyznaje `SELECT` na 11 tabelach wymienionych poniżej, blokuje zapis i wykonywanie
procedur w tej bazie oraz wyklucza odziedziczone uprawnienie `CONTROL` do schematu
`WorkstationMessagingContainer`, jeśli schemat istnieje. Przed zatwierdzeniem
transakcji sprawdza uprawnienia do tabel w kontekście nowego użytkownika.
Nie zmienia ustawień Sfery ani uprawnień innych kont.

## Uruchomienie MCP ERP

Potrzebujesz Docker Compose z kontenerami Linux i dostępnej przez TCP instancji SQL Server.
Obraz instaluje Microsoft ODBC Driver 18 z akceptacją [warunków Microsoft](https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server).

1. Ustaw `ERP_ODBC` w `.env` według wzoru z `.env.example`. Wskaż port TCP instancji, bazę oraz konto do odczytu. Nazwa `host.docker.internal` wskazuje host Dockera. Port nazwanej instancji może się zmieniać. Użyj nazwy zgodnej z certyfikatem i zaufanego urzędu certyfikacji.
2. Przyznaj dedykowanemu użytkownikowi wyłącznie `SELECT` na potrzebnych tabelach w schemacie `ModelDanychContainer`. Są to `Asortymenty`, `Cenniki`, `PozycjeCennika`, `JednostkiMiarAsortymentow`, `JednostkiMiar`, `Waluty`, `StanyMagazynowe`, `Magazyny`, `Podmioty`, `Dokumenty` i `StatusyDokumentow`. Opcja `ApplicationIntent=ReadOnly` sama nie ogranicza uprawnień użytkownika.
3. Uruchom usługi z katalogu repozytorium.

```powershell
docker compose up -d --build --wait erp
docker compose ps
```

Adres Streamable HTTP wewnątrz sieci Compose to `http://erp:8000/mcp`.
Usługa nie publikuje portów na hoście. Dostęp do sieci ERP powinny mieć tylko
zaufane usługi. Kontrola `/health` sprawdza proces. Połączenie z bazą otwiera się
przy wywołaniu narzędzia. Bez `ERP_ODBC` można sprawdzić katalog narzędzi.

## Zakres odczytu

| Narzędzie | Wynik |
| --- | --- |
| `products` | Nazwa, symbol i ceny z bazowych cenników o statusie 1 |
| `stock` | Ilość dostępna w jednostce magazynowej według magazynu, opcjonalnie poniżej progu |
| `sales` | Lista dokumentów FS i PA z okresu |
| `turnover` | Liczba dokumentów i suma netto oraz brutto według waluty |
| `contractors` | Identyfikator i nazwa skrócona aktywnego podmiotu |
| `orders` | ZK albo ZD, numer, data, status i termin realizacji |

Narzędzia przyjmują parametry biznesowe. Zapytania SQL są stałe i parametryzowane.
Limit wynosi 50 wierszy. Pole `truncated` informuje o pominiętych wierszach.
Kwoty zachowują precyzję dziesiętną jako tekst. Zakres dat ISO obejmuje oba końce
i maksymalnie 366 dni. Zestawienie sprzedaży sumuje nieunieważnione FS i PA
po rabacie według `DataWydaniaWystawienia`. Pomija korekty i może podwójnie policzyć
sprzedaż przy fakturach do paragonów. Przed użyciem tego zestawienia do rozliczeń
uzgodnij definicję obrotu z raportem firmy.

## MCP Knowledge i wyszukiwanie dokumentacji

Skopiuj plik `Dokumentacja_bazy_danych_nexo.htm` z własnego SDK do `data/docs`.
Importer czyta plik SDK w kodowaniu Windows-1250 i dodatkowe instrukcje Markdown
lub TXT w UTF-8. W indeksie każda tabela SDK stanowi odrębny dokument z kotwicą HTML.
Usługa nie indeksuje plików CHM ani PDF.

```powershell
docker compose build knowledge
docker compose run --rm index
docker compose up -d --wait knowledge
docker compose exec -T knowledge python -m evaluation.rag
```

Przy pierwszej budowie pobierane są tokenizer i wagi [multilingual E5 small w wersji ONNX](https://huggingface.co/Xenova/multilingual-e5-small).
Skrypt sprawdza sumy kontrolne. Obliczenia wektorów odbywają się lokalnie na CPU
według [instrukcji E5](https://huggingface.co/intfloat/multilingual-e5-small).
Po zmianie dokumentów powtórz `docker compose run --rm index`. Import zastępuje cały
indeks w jednej transakcji. Przy błędzie lub pustym katalogu zachowuje poprzednią wersję.

Za wyszukiwanie informacji (IR) odpowiada narzędzie `search_docs(question, limit=5)`
udostępniane przez serwer MCP Knowledge pod adresem
`http://knowledge:8000/mcp` w wewnętrznej sieci Compose. Zwraca nazwę dokumentu,
lokalizację źródła i treść fragmentu. Łączy 40 najbliższych wektorów według odległości
cosinusowej z maksymalnie 40 wynikami pełnotekstowymi za pomocą Reciprocal Rank Fusion.
Konto `knowledge_reader` ma tylko odczyt tabeli fragmentów. Uprawnienia do odbudowy
indeksu i dostęp do katalogu dokumentów ma osobny kontener `index`.

### Pomiar wyszukiwania

[Zestaw 36 pytań](evaluation/rag.json) zawiera dla każdego pytania oczekiwaną sekcję,
odpowiedź wzorcową i wyrażenia potwierdzające odpowiedź. Skrypt przekazuje do MCP
wyłącznie pytanie. Sprawdza pozycję pierwszego trafienia sekcji i obecność wszystkich
wymaganych wyrażeń w jednym fragmencie właściwej sekcji wśród pięciu wyników.
MRR@5 to średnia odwrotność pozycji pierwszego trafienia, z zerem przy braku trafienia.
Te metryki oceniają etap **IR** w procesie **RAG**. Trafienie właściwego fragmentu
nie gwarantuje poprawnej odpowiedzi LLM. Do jej osobnej oceny służą odpowiedzi wzorcowe.

Pomiar lokalny z 24.12.2026 obejmował 1501 sekcji i 3934 fragmenty z pliku
HTML w SDK 59.2.1.9164. Nagłówek pliku wskazuje wersję 59.2.0.9147.

| Ranking | Sekcja na 1. miejscu | Sekcja w 5 wynikach | Fragment z potwierdzeniem w 5 wynikach | MRR@5 |
| --- | ---: | ---: | ---: | ---: |
| Początkowy, z ts_rank | 24/36 | 35/36 | 32/36 | 0,794 |
| Po nadaniu większej wagi rzadkim słowom i odfiltrowaniu ogólnych wyrażeń | 30/36 | 36/36 | 36/36 | 0,903 |

Ten sam zestaw posłużył do ulepszenia rankingu i ponownego pomiaru.
Wyniki opisują pytania o strukturę bazy z tego zestawu. Skuteczność dla nowych pytań
i instrukcji użytkownika wymaga odrębnej weryfikacji.

## Weryfikacja na Windows

Wymagane są uv, Python 3.11–3.13 i ODBC Driver 18. Zwykłe uruchomienie pomija testy demo.

```powershell
uv sync --frozen --extra knowledge
uv run --extra knowledge pytest -q
uv run --extra knowledge ruff check
```

Do integracji użyj lokalnej kopii demonstracyjnej. Poniższe ustawienie ufa certyfikatowi
lokalnej instancji testowej i korzysta z uprawnień konta Windows.
Testy uruchamiają osobny proces MCP przez stdio i wykonują wyłącznie odczyty.

```powershell
$env:DEMO_ODBC='Driver={ODBC Driver 18 for SQL Server};Server=.\INSERTNEXO;Database=Nexo_Demo_2;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;ApplicationIntent=ReadOnly'
uv run --extra knowledge pytest -q
```

### Wyniki dla Nexo_Demo_2

Oczekiwania z osobnych odczytów kontrolnych SQL na lokalnym zestawie demonstracyjnym
z 24.12.2026. Inne kopie demo mogą mieć inne dane.

| Przypadek | Wartość kontrolna | MCP |
| --- | --- | --- |
| Balsam do ciała nawilżający | BANAW200 | zgodny |
| MAG, dostępne poniżej 50 | ZESO20 × 18, OPKSK × 38, OPKKR × 40 | zgodny |
| Marzec 2026 | 12 dokumentów, 34 493,79 PLN netto i 38 560,39 PLN brutto | zgodny |

Wynik odczytów MCP wynosi 3/3.

### Pomiar z modelem lokalnym

Po uruchomieniu usług `llm` i `knowledge` z plikiem `compose.windows.yaml` i ustawieniu
`DEMO_ODBC` uruchom `uv run --frozen python -m evaluation.erp`. Skrypt uruchamia
FastAPI w procesie testowym, ustawia lokalne adresy modelu i MCP Knowledge, a także
oddzielną, tymczasową historię. Każde pytanie rozpoczyna nową rozmowę.

Skrypt wymaga właściwego narzędzia, zgodności wyników z danymi kontrolnymi i obecności
oczekiwanych wartości w tekście odpowiedzi. Dla stanu sprawdza również magazyn i próg,
dla obrotów obie daty i przypisanie kwot do etykiet. Kontrola tekstowa wykorzystuje
wyrażenia regularne. Może odrzucić poprawną odpowiedź o innym układzie lub przeoczyć
dodatkową błędną informację. Pełne odpowiedzi są drukowane do ręcznego przeglądu.

Pomiar z 24.12.2026 na `Nexo_Demo_2` wykonano lokalnie na CPU z Ollamą 0.40.25
i modelem `qwen3:4b-instruct` (ID `0edcdef34593`, temperatura 0).

| Przypadek | Narzędzie i dane MCP | Pierwsza odpowiedź LLM | Po zmianie prezentacji |
| --- | --- | --- | --- |
| Balsam do ciała nawilżający 200 ml | zgodne | BANAW200 | BANAW200 |
| MAG, dostępne poniżej 50 | zgodne | błędnie zgłoszono brak produktów | 3 zgodne symbole i ilości |
| Marzec 2026 | zgodne | 12 dokumentów, zgodne kwoty | 12 dokumentów, zgodne kwoty |

W obu przebiegach model poprawnie dobrał narzędzia i parametry w 3/3 przypadków.
Pierwotnie poprawne były 2/3 swobodnie wygenerowanych odpowiedzi. Po wprowadzeniu
raportów liczbowych z danych MCP poprawne były 3/3 odpowiedzi aplikacji.
To powtórzenie tych samych trzech pytań na jednej kopii demo. Dodatkowo pytanie
o długość symbolu waluty przez API z tokenem dokumentacji zwróciło 3 znaki
z właściwym źródłem `Waluty`. Dla pozostałych pytań z zestawu RAG oceniono tylko
[wyszukiwanie informacji (IR)](#pomiar-wyszukiwania).
