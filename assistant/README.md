# Backend i serwery MCP

Ten sam pakiet Pythona zawiera kod kilku procesów. W Compose każdy z nich uruchamia
osobny moduł. Pełny [schemat połączeń](../README.md#jak-działa-system) pokazuje też Vue i Sferę.

## Obsługa żądań

| Plik | Odpowiedzialność |
| --- | --- |
| [api.py](api.py) | FastAPI, weryfikacja tokenów, trasy czatu i zleceń, serwowanie zbudowanego Vue |
| [orchestrator.py](orchestrator.py) | Kontekst rozmowy, komunikacja z LLM, walidacja wywołań MCP i generowanie odpowiedzi w procesie RAG |
| [product_chat.py](product_chat.py) | Wyszukiwanie po symbolu oraz propozycja nazwy z czatu na podstawie aktualnego odczytu ERP |
| [reports.py](reports.py) | Formatowanie źródłowych wyników wszystkich sześciu narzędzi ERP, obsługa braków i wyników częściowych |
| [state.py](state.py) | SQLite, rozmowy właściciela tokenu, usuwanie historii, audyt i tabele zleceń |
| [changes.py](changes.py) | Podgląd zmiany nazwy, decyzja operatora, terminy i obsługa adaptera Sfery |
| [windows.py](windows.py) | Lokalny start FastAPI z MCP ERP przez stdio i pozostałymi usługami w Dockerze |

## Dane i dokumentacja

| Moduł | Zastosowanie |
| --- | --- |
| [erp.py](erp.py) | Serwer MCP ERP. Stałe zapytania SELECT z parametrami ODBC. Odczyt `product_snapshot` służy wyłącznie do podglądu zmiany. |
| [knowledge.py](knowledge.py) | Serwer MCP Knowledge odpowiada za [wyszukiwanie informacji (IR) w procesie RAG](../README.md#jak-działa-rag). Łączy wyniki wyszukiwania wektorowego i tekstowego w PostgreSQL. |
| [documents.py](documents.py) | Rozpoznawanie sekcji HTML z SDK, import Markdown i TXT, podział na fragmenty oraz normalizacja słów. |
| [embeddings.py](embeddings.py) | Lokalne wektory E5 dla dokumentów i pytań, obliczane przez ONNX Runtime. |
| [index.py](index.py) | Jednorazowe przygotowanie tabel, uprawnień i indeksu w PostgreSQL. |

Przy dodawaniu narzędzia ERP przygotuj funkcję formatującą i wpis w `REPORTS`
w `reports.py`. Klucze tego słownika wyznaczają zbiór narzędzi ERP dostępnych
modelowi. Sprawdź zakres uprawnień [konta SQL](../scripts/setup_erp_reader.py)
oraz [testy ERP](../tests/test_erp.py). Operacje zapisu obsługuje
[adapter Sfery](../sfera/README.md).
