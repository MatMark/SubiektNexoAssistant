"""Jednorazowa konfiguracja konta MCP ERP na lokalnym SQL Server z Windows."""

import argparse
import re
import secrets
from contextlib import closing
from io import StringIO

import pyodbc
from dotenv import dotenv_values

from scripts.init_env import ROOT, SETTING, save_env

LOGIN = "subiekt_nexo_assistant_ro"
TABLES = (
    "Asortymenty",
    "Cenniki",
    "PozycjeCennika",
    "JednostkiMiarAsortymentow",
    "JednostkiMiar",
    "Waluty",
    "StanyMagazynowe",
    "Magazyny",
    "Podmioty",
    "Dokumenty",
    "StatusyDokumentow",
)


def connection(host, port, database, trust):
    if (
        not 1 <= port <= 65535
        or not re.fullmatch(r"[\w .-]{1,128}", database)
        or not database.strip()
    ):
        raise ValueError("Sprawdź port i nazwę bazy.")
    return (
        f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{host},{port};Database={database};"
        f"Encrypt=yes;TrustServerCertificate={'yes' if trust else 'no'};"
    )


def configure_odbc(source, dsn):
    lines = source.splitlines()
    indices = [
        i for i, line in enumerate(lines) if (m := SETTING.match(line)) and m[1] == "ERP_ODBC"
    ]
    if len(indices) != 1:
        raise ValueError(
            "Wymagany jeden wpis ERP_ODBC. Sprawdź .env i uruchom scripts/init_env.py."
        )
    current = dotenv_values(stream=StringIO(source), interpolate=False)["ERP_ODBC"]
    if current and not re.fullmatch(
        r"Driver=\{ODBC Driver 18 for SQL Server\};Server=tcp:host\.docker\.internal,\d+;"
        r"Database=[\w .-]+;UID=(?:assistant_ro|subiekt_nexo_assistant_ro);"
        r"PWD=(?:TWOJE_HASLO|UZUPELNIJ);Encrypt=yes;TrustServerCertificate=(?:yes|no);"
        r"ApplicationIntent=ReadOnly;?",
        current,
    ):
        raise ValueError("ERP_ODBC jest już skonfigurowane. Zachowano dotychczasowe ustawienia.")
    lines[indices[0]] = f"ERP_ODBC='{dsn}'"
    return "\n".join(lines) + "\n"


def create_reader(cursor, password):
    if tuple(
        cursor.execute(
            "SELECT SUSER_ID(?), USER_ID(?), CONVERT(int,SERVERPROPERTY('IsIntegratedSecurityOnly'))",
            LOGIN,
            LOGIN,
        ).fetchone()
    ) != (None, None, 0):
        raise ValueError("Login lub użytkownik już istnieje albo serwer wymaga logowania Windows.")
    # CREATE LOGIN wymaga literału. Hasło powstaje lokalnie ze stałego alfabetu.
    if not re.fullmatch(r"Az9_[0-9a-f]{64}", password):
        raise ValueError("Nieprawidłowy format wygenerowanego hasła.")
    cursor.execute(
        f"CREATE LOGIN [{LOGIN}] WITH PASSWORD='{password}', CHECK_POLICY=ON, CHECK_EXPIRATION=OFF"
    )
    cursor.execute(f"CREATE USER [{LOGIN}] FOR LOGIN [{LOGIN}]")
    cursor.execute(f"DENY INSERT, UPDATE, DELETE, EXECUTE TO [{LOGIN}]")
    # W bazie demo rola public ma CONTROL na tym schemacie.
    if cursor.execute("SELECT SCHEMA_ID('WorkstationMessagingContainer')").fetchval() is not None:
        cursor.execute(f"DENY CONTROL ON SCHEMA::[WorkstationMessagingContainer] TO [{LOGIN}]")
    for table in TABLES:
        cursor.execute(f"GRANT SELECT ON OBJECT::[ModelDanychContainer].[{table}] TO [{LOGIN}]")
    cursor.execute(f"EXECUTE AS USER = '{LOGIN}'")
    try:
        permissions = cursor.execute("""
            SELECT SCHEMA_NAME(t.schema_id), t.name, p.permission_name
            FROM sys.tables t
            CROSS APPLY sys.fn_my_permissions(
                QUOTENAME(SCHEMA_NAME(t.schema_id)) + '.' + QUOTENAME(t.name), 'OBJECT'
            ) p
            WHERE t.is_ms_shipped=0 AND p.subentity_name=''
        """).fetchall()
        if {tuple(row) for row in permissions} != {
            ("ModelDanychContainer", table, "SELECT") for table in TABLES
        }:
            raise ValueError("Uprawnienia do tabel różnią się od oczekiwanych. Wycofano zmiany.")
    finally:
        cursor.execute("REVERT")


def setup(port, database, trust):
    path = ROOT / ".env"
    original = path.read_text(encoding="utf-8-sig")
    password = "Az9_" + secrets.token_hex(32)
    reader = connection("host.docker.internal", port, database, trust)
    updated = configure_odbc(
        original, reader + f"UID={LOGIN};PWD={password};ApplicationIntent=ReadOnly"
    )
    admin = connection("localhost", port, database, trust) + "Trusted_Connection=yes"
    with closing(pyodbc.connect(admin, timeout=8, autocommit=False)) as db:
        cursor = db.cursor()
        if cursor.execute("SELECT DB_NAME()").fetchval() != database:
            raise ValueError("Niezgodna nazwa bazy.")
        create_reader(cursor, password)
        # Zamknięcie połączenia bez commit wycofa również CREATE LOGIN.
        save_env(path, updated, original)
        try:
            db.commit()
        except pyodbc.Error:
            raise SystemExit("Sprawdź stan konta SQL. Dane logowania pozostały w .env.") from None
    print(f"Utworzono {LOGIN} w {database}. Zaktualizowano ERP_ODBC w .env.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--database", required=True)
    parser.add_argument(
        "--trust-local-certificate", action="store_true", help="Tylko do lokalnego demo"
    )
    args = parser.parse_args()
    try:
        setup(args.port, args.database, args.trust_local_certificate)
    except pyodbc.Error as error:
        raise SystemExit(
            f"Błąd SQL Server ({error.args[0]}). Sprawdź instancję, tabele i uprawnienia."
        ) from None
    except (ValueError, RuntimeError, OSError) as error:
        raise SystemExit(str(error)) from None
