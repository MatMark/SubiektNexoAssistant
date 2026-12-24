# Kod aplikacji Vue

[main.ts](main.ts) montuje aplikację w [index.html](../index.html).
Główny komponent [App.vue](App.vue) obsługuje logowanie, formularz pytania,
wybór źródła, listę rozmów, wyszukiwanie, usuwanie i podgląd audytu.

| Plik                                 | Rola w interfejsie                                                                                   |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| [api.ts](api.ts)                     | Typy danych, żądania HTTP z tokenem, obsługa błędów oraz polskie etykiety narzędzi i zdarzeń         |
| [Answer.vue](Answer.vue)             | Odpowiedź, kopiowanie tekstu, formatowanie liczb i dat, tabele ERP i fragmenty dokumentów            |
| [RenameDialog.vue](RenameDialog.vue) | Podgląd, sprawdzanie dostępności adaptera Sfery i decyzja operatora |
| [RenameNotice.vue](RenameNotice.vue) | Potwierdzenie przyjęcia zlecenia w czacie, odświeżanie statusu i wynik zapisu |
| [prompts.ts](prompts.ts)             | Przykładowe pytania i oznaczenia źródeł w bibliotece                                                 |
| [style.css](style.css)               | Układ czatu, motywy, panel boczny, okna dialogowe i widok mobilny                                    |

Token jest przechowywany w pamięci karty. Po odświeżeniu trzeba zalogować się ponownie.
Historia pochodzi z [FastAPI](../../assistant/api.py). Usunięcie rozmowy wymaga
potwierdzenia, a po udanym żądaniu Vue odświeża listę i wyniki wyszukiwania.

## Jak czat potwierdza zmianę nazwy

Po kliknięciu **Zatwierdź zapis** Vue przekazuje do API decyzję i identyfikator
rozmowy. API sprawdza właściciela rozmowy i wiąże zlecenie z ostatnią odpowiedzią.
Po przyjęciu decyzji okno zamyka się, a czat pokazuje symbol, starą i proponowaną
nazwę. Podgląd i anulowanie nie dodają wpisu do rozmowy.

W otwartym czacie Vue odpytuje `GET /api/renames/{id}` do czasu otrzymania wyniku.
Sukces pojawia się po potwierdzeniu zapisu przez adapter. Konflikt wersji,
odrzucenie i wygaśnięcie mają oddzielne komunikaty. Przy nieznanym wyniku
sprawdź produkt w nexo przed kolejną próbą. Po utracie połączenia aplikacja
ponawia tylko odczyt stanu.

Po ponownym otwarciu rozmowy Vue pobiera z historii bieżące statusy zleceń
i wznawia sprawdzanie oczekujących. Wcześniejsze tabele zachowują dane z chwili
odczytu. Usunięcie rozmowy usuwa powiązanie ze zleceniem. Zatwierdzona operacja
pozostaje w kolejce lub dzienniku i może zostać wykonana.

[Uruchamianie interfejsu](../README.md) · [Testy w przeglądarce](../tests/README.md)
