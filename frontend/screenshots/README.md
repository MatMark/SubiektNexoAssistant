# Zrzuty interfejsu Vue

[Galeria w głównym README](../../README.md#zrzuty-ekranu) pokazuje przebieg
rozmowy, od wyboru źródła po sprawdzenie danych i zatwierdzenie zmiany nazwy.

| Pliki | Widok |
| --- | --- |
| [start.png](start.png) | Nowa rozmowa z przykładowymi pytaniami |
| [magazyn.png](magazyn.png) | Produkty poniżej progu dostępności w magazynie MAG |
| [obroty.png](obroty.png) | Raport sprzedaży za miesiąc w trybie ciemnym |
| [dokumentacja.png](dokumentacja.png) | Odpowiedź z rozwiniętym fragmentem dokumentacji |
| [podglad.png](podglad.png) | Proponowana nazwa produktu przed otwarciem podglądu |
| [potwierdzenie.png](potwierdzenie.png) | Przyjęcie zlecenia i potwierdzenie zapisu w rozmowie |

Zrzuty wykonano w Chrome za pomocą Playwright. Przeglądarka wczytała Vue
z kontenera API, a Playwright przechwycił żądania do API i zwrócił dane
demonstracyjne. Przy aktualizacji zrzutów używaj przykładowej historii rozmów
i symuluj odpowiedzi adaptera Sfery. Pliki służą wyłącznie do dokumentacji
i pozostają poza katalogiem `public`.
