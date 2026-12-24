# Interfejs rozmowy

Vue 3 i TypeScript obsługują czat, historię, tabele ERP, fragmenty dokumentacji
i zatwierdzanie zmiany nazwy produktu. Przeglądarka wysyła żądania do FastAPI
przez względne adresy `/api/*` i `/health`.

| Ścieżka | Zawartość |
| --- | --- |
| [src](src/README.md) | Komponenty Vue, obsługa API, style i przykładowe pytania |
| [public](public/README.md) | Grafiki SVG dostępne ze stałych adresów |
| [screenshots](screenshots/README.md) | Zrzuty ekranu do dokumentacji projektu |
| [tests](tests/README.md) | Scenariusze Playwright w Chrome |
| [index.html](index.html) | Dokument startowy i punkt montowania Vue |
| [vite.config.js](vite.config.js) | Konfiguracja Vue, proxy API i odświeżanie plików w Dockerze |
| [package.json](package.json), [package-lock.json](package-lock.json) | Polecenia npm i wersje zależności |
| [tsconfig.json](tsconfig.json), [playwright.config.js](playwright.config.js) | Sprawdzanie typów i uruchamianie testów |

## Uruchamianie

Po [pierwszej konfiguracji](../QUICKSTART.md) uruchom w katalogu głównym projektu
`docker compose --profile local up -d --build --wait`. FastAPI udostępnia
[gotowy interfejs](http://127.0.0.1:18080) z obrazu `api`.

Do edycji Vue z odświeżaniem zmian uruchom
`docker compose --profile local --profile dev up -d --build --wait`
i otwórz [Vite](http://127.0.0.1:5173). Ten widok korzysta z tego samego
backendu i tej samej historii. Przy lokalnym Node.js możesz też wykonać
`npm ci` i `npm run dev` w katalogu `frontend`.
