# Subiekt Nexo Assistant

Asystent do rozmowy o danych Subiekta nexo i dokumentacji InsERT. Projekt powstaje etapami.
Gotowe są serwery MCP ERP z odczytem Microsoft SQL Server oraz MCP Knowledge
z lokalnym wyszukiwaniem dokumentacji w PostgreSQL i pgvector. Docelowo Vue będzie
komunikować się z FastAPI, które obsłuży autoryzację, historię, audyt, API modelu
oraz klientów obu serwerów MCP. Operacje modyfikujące dane będą przechodziły wyłącznie przez adapter
C# i Sferę.

## Konfiguracja lokalna

W katalogu repozytorium wykonaj `python scripts/init_env.py`. Skrypt utworzy
`data/docs` i wygeneruje w lokalnym `.env` dwa niezależne hasła do PostgreSQL.
Pozostawi istniejące wartości. Nie usuwaj haseł przy zachowaniu wolumenu PostgreSQL.
Pliki `.env`, dokumenty i biblioteki SDK pozostają poza Git i kontekstem budowania obrazów.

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

Narzędzie `search_docs(question, limit=5)` działa pod adresem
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
Te metryki dotyczą wyszukiwania. Odpowiedzi wzorcowe służą do osobnej oceny generacji.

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

Wynik odczytów MCP wynosi 3/3. Pomiar interpretacji pytań przez LLM pozostaje osobnym etapem.
