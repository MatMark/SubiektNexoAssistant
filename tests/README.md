# Testy Pythona

Uruchom w katalogu głównym projektu z Pythonem 3.11–3.13 i uv.

```powershell
uv sync --frozen --extra knowledge
uv run --frozen --extra knowledge pytest -q
uv run --frozen --extra knowledge ruff check
```

| Zestaw | Co sprawdza |
| --- | --- |
| [test_api.py](test_api.py) | Role, katalog narzędzi, raporty, audyt i historię, także usunięcie rozmowy podczas oczekiwania na odpowiedź |
| [test_changes.py](test_changes.py) | Podgląd, potwierdzanie, uprawnienia, terminy i jednokrotne przydzielanie zleceń |
| [test_erp.py](test_erp.py) | Parametry i ograniczenia odczytów MCP ERP |
| [test_demo.py](test_demo.py) | Dane kontrolne z rzeczywistej kopii demo, podgląd i anulowanie bez zapisu w nexo |
| [test_knowledge.py](test_knowledge.py) | Przetwarzanie dokumentów i wyszukiwanie |
| [test_evaluation.py](test_evaluation.py) | Kryteria sprawdzania odpowiedzi ERP |
| [test_setup.py](test_setup.py) | Synchronizację środowiska, ochronę istniejących ustawień i listę tabel konta SQL |

Bez `DEMO_ODBC` pytest pomija testy integracyjne z bazą. Ustaw tę zmienną dla
[opisanej kopii demo](../README.md#weryfikacja-na-windows), aby je włączyć.
Wyniki zależą od danych w tej kopii. Oddzielnie uruchamia się
[testy Vue](../frontend/tests/README.md) i [pomiary z modelem](../evaluation/README.md).
