"""Rozpoznawanie symbolu i propozycji zmiany nazwy. Bez wykonywania zapisu."""

import re
from dataclasses import dataclass

from assistant.reports import product_line

SYMBOL = r"[\w.-]{1,100}"
RENAME = re.compile(
    rf"(?:proszę\s+)?(?:zmień|zmien)\s+(?:(?:jego|jej|mu)\s+)?nazw[ęe]"
    rf"(?:\s+(?:produktu|towaru|asortymentu))?"
    rf"(?:\s+(?:o\s+symbolu\s+)?(?P<symbol>{SYMBOL}))?"
    r"(?:\s+na\s+(?P<name>.+))?",
    re.IGNORECASE,
)
DETAILS = re.compile(
    r"(?:podaj|pokaż|wyświetl)\s+(?:jego\s+)?dane(?:\s+produktu)?[.?]?", re.IGNORECASE
)
HOW = re.compile(r"jak (?:to zmienić|zmienić nazwę)\??", re.IGNORECASE)
PRICE = re.compile(
    r"(?:a\s+)?(?:ile kosztuje|po ile jest|(?:jaka jest |podaj )?(?:jego |jej )?cen[aę])"
    r"(?: (?:netto|brutto))?(?: (?:produkt(?:u)? |towar(?:u)? )?([\w.-]+))?[?]?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Lookup:
    symbol: str | None
    rename: bool = False
    name: str | None = None
    product_id: int | None = None


def bare_symbol(text):
    if (
        re.fullmatch(SYMBOL, text)
        and any(c.isdigit() for c in text)
        and any(c.isalpha() for c in text)
    ):
        return text
    return None


def previous_product(history):
    if not history:
        return None, None
    last = history[-1]
    items = last["evidence"]
    if not items:
        # Starsze rozmowy mogą zawierać sam kod wpisany przez użytkownika.
        return bare_symbol(last["question"]), None
    if len(items) != 1 or items[0]["tool"] != "products":
        return None, None
    data = items[0]["data"]
    products = {(r["symbol"], r["id"]) for r in data["rows"] if r.get("symbol") and r.get("id")}
    if len(products) != 1 or data.get("truncated"):
        return None, None
    symbol, product_id = products.pop()
    code = bare_symbol(last["question"])
    if code and code.casefold() != symbol.casefold():
        return None, None
    return symbol, product_id


def parse(question, history):
    if symbol := bare_symbol(question):
        return Lookup(symbol)
    if match := RENAME.fullmatch(question):
        symbol, product_id = match["symbol"], None
        if not symbol:
            symbol, product_id = previous_product(history)
        name = (match["name"] or "").strip()
        for opening, closing in [('"', '"'), ("„", "”"), ("“", "”"), ("'", "'")]:
            if name.startswith(opening) and name.endswith(closing):
                name = name[1:-1].strip()
                break
        return Lookup(symbol, True, name or None, product_id)
    price = PRICE.fullmatch(question)
    if price and price[1] and (code := bare_symbol(price[1])):
        return Lookup(code)
    if DETAILS.fullmatch(question) or HOW.fullmatch(question) or (price and not price[1]):
        symbol, product_id = previous_product(history)
        if symbol:
            return Lookup(symbol, bool(HOW.fullmatch(question)), product_id=product_id)
    return None


def reply(lookup, data, can_rename):
    rows = [
        r for r in data["rows"] if (r.get("symbol") or "").casefold() == lookup.symbol.casefold()
    ]
    item = {"tool": "products", "arguments": {"term": lookup.symbol}, "data": data}
    if not rows:
        text = f"Nie znaleziono produktu o dokładnym symbolu {lookup.symbol}. Sprawdź symbol."
    elif data.get("truncated") or len({r["id"] for r in rows}) != 1:
        text = "Wynik jest niejednoznaczny. Sprawdź symbol i wybierz produkt w tabeli."
    elif lookup.product_id is not None and lookup.product_id != rows[0]["id"]:
        text = "Symbol wskazuje teraz inny produkt. Sprawdź kartotekę i wyszukaj go ponownie."
    else:
        # Kilka cenników może dotyczyć tego samego produktu.
        item["data"] = {**data, "rows": rows}
        product = rows[0]
        text = "\n".join(product_line(row) for row in rows)
        if lookup.rename:
            if not can_rename:
                text += "\nZmiany są wyłączone w API. Sprawdź SFERA_WRITES i uruchom ponownie usługę api."
            elif lookup.name == product["name"]:
                text += "\nProdukt ma już tę nazwę."
            else:
                if lookup.name:
                    item["suggested_name"] = lookup.name
                    text += f"\nProponowana nazwa to „{lookup.name}”."
                text += "\nWybierz „Zmień nazwę”, sprawdź podgląd i zatwierdź zapis przez Sferę. Nic jeszcze nie zapisano."
    return {"answer": text, "evidence": [item]}
