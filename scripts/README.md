# Skrypty konfiguracyjne

Wykonuj polecenia z katalogu głównego projektu. Na początek wystarczy
[krótka instrukcja uruchomienia](../QUICKSTART.md).

| Skrypt | Kiedy i jak go użyć |
| --- | --- |
| [init_env.py](init_env.py) | `python scripts/init_env.py` tworzy `data/docs`, uzupełnia lokalny `.env` według szablonu i generuje brakujące sekrety. Zachowuje już ustawione wartości. |
| [setup_erp_reader.py](setup_erp_reader.py) | Jednorazowa konfiguracja konta SQL dla kontenera ERP. `uv run --frozen python -m scripts.setup_erp_reader --help` wyświetla parametry. |
| [download_e5.py](download_e5.py) | Docker uruchamia go przy budowaniu obrazu Knowledge. Pobiera tokenizer i wagi ONNX określonej rewizji, po czym sprawdza ich sumy SHA-256. |
| [run_sfera.py](run_sfera.py) | Uruchamia adapter Windows. Czyta [dane operatora](../README.md#dane-logowania-operatora-nexo) z lokalnego `.env`, a o brakujące wartości pyta w terminalu. |

Skrypt [konta SQL](../README.md#konto-sql-do-odczytu-z-dockera) tworzy login i użytkownika,
ustawia uprawnienia do tabel oraz aktualizuje `ERP_ODBC`. Przy zmianie portu istniejącej
instancji popraw sam adres w `.env`. Do odczytu danych nie trzeba uruchamiać
[adaptera Sfery](../sfera/README.md).
