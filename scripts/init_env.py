"""Dodaj brakujące hasła do lokalnego .env bez nadpisywania ustawień."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = root / ".env"
source = env if env.exists() else root / ".env.example"
lines = source.read_text(encoding="utf-8").splitlines()
for key in ("POSTGRES_PASSWORD", "KNOWLEDGE_PASSWORD", "API_TOKEN", "DOCS_TOKEN", "SFERA_TOKEN"):
    for i, line in enumerate(lines):
        if line.startswith(key + "="):
            if line == key + "=":
                lines[i] += secrets.token_hex(32)
            break
    else:
        lines.append(key + "=" + secrets.token_hex(32))
for key, default in (("SFERA_WRITES", "0"), ("SFERA_SERVER", ""), ("SFERA_DATABASE", "")):
    if not any(line.startswith(key + "=") for line in lines):
        lines.append(key + "=" + default)
if not env.exists():
    lines = ["ERP_ODBC=" if s.startswith("ERP_ODBC=") else s for s in lines]
env.write_text("\n".join(lines) + "\n", encoding="utf-8")
(root / "data/docs").mkdir(parents=True, exist_ok=True)
