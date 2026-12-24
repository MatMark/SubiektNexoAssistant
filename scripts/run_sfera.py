"""Uruchom adapter na stacji Windows, przekazując wyłącznie ustawienia Sfery."""

import os
import subprocess
from getpass import getpass
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "sfera/bin/Release/net8.0-windows10.0.17763.0/win-x64/SferaAdapter.exe"


def adapter_env(path):
    env = dotenv_values(path, interpolate=False)
    if env.get("SFERA_WRITES") != "1":
        raise SystemExit("Zapis wyłączony w .env.")
    sdk = os.getenv("NEXO_SDK") or env.get("NEXO_SDK")
    if not sdk or not (Path(sdk) / "Bin/InsERT.Moria.Sfera.dll").is_file():
        raise SystemExit("Ustaw NEXO_SDK w .env lub w PowerShell na katalog SDK nexo.")
    if not EXE.is_file():
        raise SystemExit("Skompiluj adapter w trybie Release według instrukcji z README.")
    settings = {
        key: env.get(key)
        for key in ("SFERA_WRITES", "SFERA_TOKEN", "SFERA_SERVER", "SFERA_DATABASE")
    }
    if not all(settings.values()):
        raise SystemExit("Uzupełnij konfigurację SFERA_* w .env.")
    settings["NEXO_SDK"] = sdk
    login = (env.get("SFERA_OPERATOR") or "").strip()
    password = env.get("SFERA_PASSWORD")
    if password and not login:
        raise SystemExit("Podaj SFERA_OPERATOR dla zapisanego hasła lub opróżnij SFERA_PASSWORD.")
    settings["SFERA_OPERATOR"] = login or input("Login operatora nexo > ").strip()
    settings["SFERA_PASSWORD"] = password or getpass("Hasło operatora nexo > ")
    if not settings["SFERA_OPERATOR"] or not settings["SFERA_PASSWORD"]:
        raise SystemExit("Wymagany login i hasło operatora nexo.")
    process_env = os.environ.copy()
    for key in (
        "API_TOKEN",
        "DOCS_TOKEN",
        "POSTGRES_PASSWORD",
        "KNOWLEDGE_PASSWORD",
        "ERP_ODBC",
        "DEMO_ODBC",
        "LLM_API_KEY",
    ):
        process_env.pop(key, None)
    return {**process_env, **settings}


if __name__ == "__main__":
    run = subprocess.run([str(EXE), "--run"], check=False, env=adapter_env(ROOT / ".env"))
    raise SystemExit(run.returncode)
