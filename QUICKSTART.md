# Szybki start Asystenta nexo

Uruchom Docker Desktop w trybie kontenerów Linux i otwórz PowerShell w katalogu
projektu. Polecenia zakładają lokalny model Qwen3 i SQL Server na hoście.
Docker buduje Vue i uruchamia je razem z FastAPI. Nie musisz instalować Node.js.

## Codzienne uruchamianie

Jeśli masz już `.env`, pobrany model i gotowy indeks dokumentacji, wystarczy jedno polecenie.
Przy pierwszej instalacji przejdź najpierw do [konfiguracji](#pierwsza-instalacja).

Jeśli chcesz ograniczyć aplikację do odczytu, przed startem sprawdź, czy w `.env`
jest `SFERA_WRITES=0`. Możesz też ustawić `$env:SFERA_WRITES='0'` w bieżącym
PowerShellu przed poleceniem Compose. Adapter Sfery uruchamia się osobno na Windows.

```powershell
docker compose --profile local up -d --build --wait
```

1. Otwórz [Asystenta nexo](http://127.0.0.1:18080) i kliknij **Zaloguj się**.
2. Wklej w oknie logowania wartość `API_TOKEN` z lokalnego `.env` dla ERP i dokumentacji
   lub `DOCS_TOKEN` dla samej dokumentacji. Zachowaj tokeny dla siebie.
3. Na bazie demonstracyjnej zapytaj „Jaki symbol ma Balsam do ciała nawilżający 200 ml?”.
   W kopii `Nexo_Demo_2` oczekiwany symbol to `BANAW200`. Dla dokumentacji spróbuj
   „Jaką długość ma symbol waluty według dokumentacji nexo?” i rozwiń źródło **Waluty**.

## Pierwsza instalacja

1. Zainstaluj Python 3.11–3.13 i uruchom `python scripts/init_env.py`. Powstaną
   lokalny `.env` z losowymi tokenami i hasłami oraz katalog `data/docs`.
2. Do odczytu ERP ustaw `ERP_ODBC` według przykładu w `.env.example`. Użyj portu TCP
   swojej instancji oraz konta SQL z dostępem do odczytu. Jeśli potrzebujesz nowego
   konta, skorzystaj z [instrukcji konfiguracji SQL](README.md#konto-sql-do-odczytu-z-dockera).
   Do pracy z samą dokumentacją zostaw `ERP_ODBC=`.
3. Skopiuj `Dokumentacja_bazy_danych_nexo.htm` z własnego SDK do `data/docs`.
   Pobierz model, zbuduj obraz wyszukiwarki i zaindeksuj dokumentację.

```powershell
docker compose up -d --wait llm
docker compose exec -T llm ollama pull qwen3:4b-instruct
docker compose build knowledge
docker compose run --rm index
```

Wróć do [codziennego uruchamiania](#codzienne-uruchamianie). Po zmianie dokumentów
powtórz tylko `docker compose run --rm index`. Import zastępuje cały indeks.

## Kiedy użyć dodatkowych opcji

| Cel | Jak uruchomić |
| --- | --- |
| Rozmowa z asystentem na Windows, Linux lub macOS | Profil `local` i [port 18080](http://127.0.0.1:18080). Gotowy frontend działa w kontenerze `api`. |
| Edycja Vue z automatycznym odświeżaniem | `docker compose --profile local --profile dev up -d --build --wait`. Otwórz [Vite na porcie 5173](http://127.0.0.1:5173). |
| Logowanie do SQL bieżącym kontem Windows | [Wariant z compose.windows.yaml](README.md#wariant-z-logowaniem-windows-do-sql-server). FastAPI i MCP ERP działają na hoście. |

Sam Docker Desktop na Windows nie wymaga `compose.windows.yaml`. Przy loginie
`subiekt_nexo_assistant_ro` wystarczy `compose.yaml`.

## Kontrola i zatrzymanie

- `docker compose --profile local --profile dev ps` pokazuje stan kontenerów.
- `docker compose --profile local logs --tail 50 api erp knowledge llm` pokazuje ostatnie logi.
- Jeśli działa czat, ale ERP nie pobiera danych, sprawdź port SQL i `ERP_ODBC`.
  Po poprawce wykonaj `docker compose up -d --wait --no-deps erp`.
- `docker compose --profile local --profile dev stop` zatrzymuje usługi i zachowuje
  model, indeks oraz historię rozmów.

Więcej informacji znajdziesz w [README](README.md).
