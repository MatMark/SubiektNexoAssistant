"""Uzupełnij lokalny .env według szablonu, zachowując istniejące ustawienia."""

import re
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
SECRETS = {"POSTGRES_PASSWORD", "KNOWLEDGE_PASSWORD", "API_TOKEN", "DOCS_TOKEN", "SFERA_TOKEN"}
SETTING = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


def synchronize(template, current):
    lines = (template if current is None else current).splitlines()
    existing = {}
    for index, line in enumerate(lines):
        if match := SETTING.match(line):
            existing[match[1]] = index
    for line in template.splitlines():
        if not (match := SETTING.match(line)):
            continue
        key = match[1]
        if key not in existing:
            existing[key] = len(lines)
            lines.append(line)
        i = existing[key]
        if key in SECRETS and re.fullmatch(
            r"""\s*(?:''|"")?\s*(?:#.*)?""", SETTING.match(lines[i])[2]
        ):
            lines[i] = f"{key}={secrets.token_hex(32)}"
    return "\n".join(lines) + "\n"


def save_env(path, content, previous):
    with NamedTemporaryFile(
        "w", dir=path.parent, prefix=".env.", encoding="utf-8", delete=False
    ) as f:
        temp = Path(f.name)
        f.write(content)
    try:
        if (path.read_text(encoding="utf-8-sig") if path.exists() else None) != previous:
            raise RuntimeError("Plik .env zmienił się w czasie konfiguracji.")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    env = ROOT / ".env"
    source = (ROOT / ".env.example").read_text(encoding="utf-8")
    previous = env.read_text(encoding="utf-8-sig") if env.exists() else None
    updated = synchronize(source, previous)
    if updated != previous:
        save_env(env, updated, previous)
    (ROOT / "data/docs").mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    main()
