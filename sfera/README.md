# Adapter Sfery na Windows

Program konsolowy C# dla Windows x64 obsługuje jedną operację biznesową,
zmianę nazwy produktu w Subiekcie nexo. Proces uruchamia się na stacji z SDK InsERT.
Łączy się z lokalnym FastAPI na porcie 18080 i sam pobiera zatwierdzone zlecenia.

| Plik | Zawartość |
| --- | --- |
| [SferaAdapter.csproj](SferaAdapter.csproj) | Projekt .NET 8, odwołania do bibliotek z `NEXO_SDK\Bin` i wymaganych plików wykonawczych |
| [Program.cs](Program.cs) | Tryby `--check` i `--run`, klient HTTP, walidacja zleceń i raportowanie wyniku |
| [Sfera.cs](Sfera.cs) | Połączenie z nexo, logowanie operatora, odczyt produktu i zapis przez obiekt biznesowy |

## Test bez logowania

Ustaw `NEXO_SDK` na katalog właściwego SDK i wykonaj w katalogu głównym projektu

```powershell
dotnet build sfera/SferaAdapter.csproj -c Release
& .\sfera\bin\Release\net8.0-windows10.0.17763.0\win-x64\SferaAdapter.exe --check
```

Test ładuje biblioteki i sprawdza walidację na sztucznym zleceniu. Faktyczny zapis
wymaga [konfiguracji Sfery](../README.md#zmiana-nazwy-produktu-przez-sferę),
uruchomienia [skryptu](../scripts/run_sfera.py) oraz decyzji operatora w Vue.
Przed zapisem adapter porównuje cel, ID, symbol, poprzednią nazwę i wersję rekordu.
Gdy wynik jest nieznany, sprawdź produkt w nexo przed kolejną próbą.
