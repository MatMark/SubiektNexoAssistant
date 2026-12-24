"""Każda tabela w pliku SDK ma własny identyfikator źródła i kotwicę HTML."""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class Chunk:
    document: str
    source: str
    body: str


def words(text: str) -> list[str]:
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    text = unicodedata.normalize("NFKD", text + " " + split).lower().replace("ł", "l")
    return list(dict.fromkeys(re.findall(r"[a-z0-9]+", text.encode("ascii", "ignore").decode())))


def chunks(lines, size=640):
    if size <= 50:
        raise ValueError("Rozmiar musi przekraczać długość zakładki 50 znaków.")
    current = ""
    for line in lines:
        if len(current) + len(line) + 1 > size and current:
            yield current
            current = ""
        while len(line) > size:
            yield line[:size]
            line = line[size - 50 :]
        current = (current + "\n" + line).strip()
    if current:
        yield current


def sdk_sections(html):
    soup = BeautifulSoup(html, "html.parser")
    for title in soup.find_all("h2"):
        match = re.fullmatch(r"\d+\. Tabela (\w+)", title.get_text(strip=True))
        if not match:
            continue
        name = match[1]
        anchor = title.find_previous_sibling("a", attrs={"name": True})
        table = title.find_next_sibling("table")
        if not table or not anchor:
            raise ValueError(f"Niepełna sekcja SDK {name}")
        info = title.find_next_sibling()
        description = info.get_text(strip=True) if info.name == "div" else ""
        lines = []
        for row in table.find_all("tr"):
            cells = [" ".join(c.get_text().split()) for c in row.find_all("td")]
            if not cells or not cells[0].isdigit():
                continue
            if len(cells) == 4:
                _, field, text, kind = cells
                lines.append(f"{field} ({kind}) {text}")
            elif len(cells) == 3:
                lines.append(cells[2])
        yield name, anchor["name"], description, lines


def documents(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if path.name.lower() == "dokumentacja_bazy_danych_nexo.htm":
            html = path.read_text(encoding="cp1250")
            found = False
            for name, anchor, description, lines in sdk_sections(html):
                found = True
                title = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
                header = f"Tabela {name} ({title}). {description[:160]}"
                for body in chunks(lines):
                    yield Chunk(name, f"{relative}#{anchor}", header + "\n" + body)
            if not found:
                raise ValueError(f"Brak sekcji SDK w {relative}")
        elif path.suffix.lower() in {".txt", ".md"}:
            for body in chunks(path.read_text(encoding="utf-8-sig").splitlines()):
                yield Chunk(relative, relative, f"{relative}\n{body}")
