"""Uruchom adapter na stacji Windows, przekazując wyłącznie ustawienia Sfery."""

import os
import subprocess
from getpass import getpass
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
env = dotenv_values(root / ".env")
exe = root / "sfera/bin/Release/net8.0-windows10.0.17763.0/win-x64/SferaAdapter.exe"
if env.get("SFERA_WRITES") != "1":
    raise SystemExit("Zapis wyłączony w .env.")
if not exe.is_file() or not os.getenv("NEXO_SDK"):
    raise SystemExit("Ustaw NEXO_SDK i skompiluj adapter w trybie Release.")
settings = {
    key: env.get(key) for key in ("SFERA_WRITES", "SFERA_TOKEN", "SFERA_SERVER", "SFERA_DATABASE")
}
if not all(settings.values()):
    raise SystemExit("Uzupełnij konfigurację SFERA_* w .env.")
settings["SFERA_OPERATOR"] = input("Login operatora nexo > ").strip()
settings["SFERA_PASSWORD"] = getpass("Hasło operatora nexo > ")
process_env = {
    k: v
    for k, v in os.environ.items()
    if k
    not in {
        "API_TOKEN",
        "DOCS_TOKEN",
        "POSTGRES_PASSWORD",
        "KNOWLEDGE_PASSWORD",
        "ERP_ODBC",
        "DEMO_ODBC",
        "LLM_API_KEY",
    }
}
run = subprocess.run([str(exe), "--run"], check=False, env={**process_env, **settings})
raise SystemExit(run.returncode)
