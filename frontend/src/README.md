# Kod aplikacji Vue

[main.ts](main.ts) montuje aplikację w [index.html](../index.html).
Główny komponent [App.vue](App.vue) obsługuje logowanie, formularz pytania,
wybór źródła, listę rozmów, wyszukiwanie, usuwanie i podgląd audytu.

| Plik                                 | Rola w interfejsie                                                                                   |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| [api.ts](api.ts)                     | Typy danych, żądania HTTP z tokenem, obsługa błędów oraz polskie etykiety narzędzi i zdarzeń         |
| [Answer.vue](Answer.vue)             | Odpowiedź, kopiowanie tekstu, formatowanie liczb i dat, tabele ERP i fragmenty dokumentów            |
| [RenameDialog.vue](RenameDialog.vue) | Propozycja nazwy z czatu, podgląd, kontakt z adapterem Sfery, decyzja operatora i sprawdzanie wyniku |
| [prompts.ts](prompts.ts)             | Przykładowe pytania i oznaczenia źródeł w bibliotece                                                 |
| [style.css](style.css)               | Układ czatu, motywy, panel boczny, okna dialogowe i widok mobilny                                    |

Token jest przechowywany w pamięci karty. Po odświeżeniu trzeba zalogować się ponownie.
Historia pochodzi z [FastAPI](../../assistant/api.py). Usunięcie rozmowy wymaga
potwierdzenia, a po udanym żądaniu Vue odświeża listę i wyniki wyszukiwania.

[Uruchamianie interfejsu](../README.md) · [Testy w przeglądarce](../tests/README.md)
