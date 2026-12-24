# Pomiary jakości ERP i RAG

Polecenia wykonuj w głównym katalogu projektu. [README](../README.md#pomiar-wyszukiwania)
zawiera wyniki pomiarów i opis ograniczeń.

## Wyszukiwanie dokumentacji

[rag.json](rag.json) zawiera 36 przypadków. Każdy ma pytanie `question`, oczekiwaną
sekcję `document`, odpowiedź wzorcową `answer` i listę wyrażeń `evidence`.

```powershell
docker compose exec -T knowledge python -m evaluation.rag
```

[rag.py](rag.py) mierzy jakość wyszukiwania informacji (IR) w [procesie RAG](../README.md#jak-działa-rag).
Skrypt wysyła do MCP Knowledge samo pytanie. Sprawdza pierwszą pozycję
właściwej sekcji, trafienia w pierwszej piątce oraz obecność wszystkich wyrażeń
w jednym fragmencie tej sekcji. Odpowiedzi wzorcowe służą do oddzielnej oceny
tekstu wygenerowanego przez LLM. Pomiar wymaga [gotowego indeksu](../README.md#mcp-knowledge-i-wyszukiwanie-dokumentacji).

## Rozmowa z lokalnym modelem o ERP

[erp.py](erp.py) uruchamia FastAPI z tymczasową historią. Dla każdego z trzech
pytań porównuje narzędzie, dane i tekst odpowiedzi z wartościami kontrolnymi
dla kopii `Nexo_Demo_2`. Pytania dotyczą produktu, niskiego stanu i obrotów.

Po ustawieniu `DEMO_ODBC` i uruchomieniu usług `knowledge` oraz `llm`
z [dodatkowym plikiem Compose](../compose.windows.yaml) wykonaj
`uv run --frozen python -m evaluation.erp`. Skrypt korzysta z lokalnych portów
18081 i 11435. [Instrukcja pomiaru](../README.md#pomiar-z-modelem-lokalnym)
opisuje sposób oceny odpowiedzi i ograniczenia porównania tekstowego.
