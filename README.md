# Subiekt Nexo Assistant

Asystent do rozmowy o danych Subiekta nexo i dokumentacji InsERT. Projekt powstaje etapami.
Gotowy jest serwer MCP ERP z odczytem Microsoft SQL Server. Docelowo Vue będzie
komunikować się z FastAPI, które obsłuży autoryzację, historię, audyt, API modelu
oraz klientów MCP ERP i MCP Knowledge. Indeks dokumentacji trafi do PostgreSQL
z pgvector. Operacje modyfikujące dane będą przechodziły wyłącznie przez adapter
C# i Sferę.

## Uruchomienie MCP ERP

Potrzebujesz Docker Compose z kontenerami Linux i dostępnej przez TCP instancji SQL Server.
Obraz instaluje Microsoft ODBC Driver 18 z akceptacją [warunków Microsoft](https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server).

1. Skopiuj `.env.example` do `.env`. Ustaw `ERP_ODBC`, właściwy port TCP instancji, bazę oraz konto do odczytu. Nazwa `host.docker.internal` wskazuje host Dockera. Port nazwanej instancji może się zmieniać. Użyj nazwy zgodnej z certyfikatem i zaufanego urzędu certyfikacji.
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
| `stock` | Ilość dostępna w jednostce podstawowej według magazynu, opcjonalnie poniżej progu |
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

## Weryfikacja na Windows

Wymagane są uv, Python 3.11–3.13 i ODBC Driver 18. Zwykłe uruchomienie pomija testy demo.

```powershell
uv sync --frozen
uv run pytest -q
uv run ruff check
```

Do integracji użyj lokalnej kopii demonstracyjnej. Poniższe ustawienie ufa certyfikatowi
lokalnej instancji testowej i korzysta z uprawnień konta Windows.
Testy uruchamiają osobny proces MCP przez stdio i wykonują wyłącznie odczyty.

```powershell
$env:DEMO_ODBC='Driver={ODBC Driver 18 for SQL Server};Server=.\INSERTNEXO;Database=Nexo_Demo_2;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;ApplicationIntent=ReadOnly'
uv run pytest -q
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
