# Testy interfejsu w Chrome

[chat.spec.js](chat.spec.js) sprawdza działania użytkownika w przeglądarce.
Playwright podstawia odpowiedzi HTTP. Scenariusze nie wymagają SQL Server,
modelu, tokenów z `.env` ani działającej Sfery.

| Scenariusz                 | Oczekiwany rezultat                                                          |
| -------------------------- | ---------------------------------------------------------------------------- |
| Rozmowa operatora          | Widać tabelę ERP, można dopytać i ponownie otworzyć rozmowę                  |
| Czytelnik dokumentacji     | Dostępne są źródła dokumentacyjne i wylogowanie                              |
| Logowanie na telefonie     | Szkic pytania pozostaje po próbie logowania                                  |
| Usunięcie aktywnej rozmowy | Anulowanie zachowuje treść, potwierdzenie czyści widok i wyniki wyszukiwania |
| Błąd usuwania na telefonie | Można ponowić próbę, a szkic innej rozmowy pozostaje                         |
| Propozycja nazwy z czatu   | Formularz przejmuje nazwę z wiadomości, a podgląd ostrzega o braku adaptera  |
| Zmiana nazwy produktu      | Po zatwierdzeniu czat potwierdza przyjęcie, a następnie zapis w nexo        |
| Powrót do rozmowy          | Czat wznawia sprawdzanie statusu i pokazuje konflikt wersji produktu         |
| Utrata połączenia          | Operator może ponowić odczyt stanu bez powtórnego zlecania zapisu           |

## Uruchamianie

Zainstaluj Chrome oraz Node.js 20 lub 22. W katalogu `frontend` wykonaj

```powershell
npm ci
npm run build
npm test
```

[Konfiguracja Playwright](../playwright.config.js) uruchamia podgląd zawartości
`frontend/dist` na porcie 14173. Po zmianie kodu ponów kompilację przed testami.
Aby uruchomić tylko scenariusze usuwania, wykonaj `npm test -- -g "usunięcie|usuwania"`.
