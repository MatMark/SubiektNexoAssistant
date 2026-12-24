"""Raporty ERP z wartości źródłowych. Model wybiera narzędzie i filtry."""

from datetime import date
from decimal import Decimal


def number(value, minimum=0):
    whole, _, digits = format(Decimal(str(value)), ",f").partition(".")
    digits = digits.rstrip("0").ljust(minimum, "0")
    return whole.replace(",", " ") + ("," + digits if digits else "")


def amounts(row):
    currency = row.get("currency")
    if not currency:
        return "Brak danych o walucie i potwierdzonych kwot."
    parts = []
    for key, label in (("net", "Netto"), ("gross", "brutto")):
        value = row.get(key)
        amount = f"{number(value, 2)} {currency}" if value is not None else "brak danych"
        parts.append(f"{label} {amount}")
    return ", ".join(parts)


def product_line(row):
    label = f"**{row['symbol']}** — {row['name']}"
    if row.get("net") is None and row.get("gross") is None:
        return f"{label} · Brak ceny w odczycie."
    price_list = row.get("price_list") or "Cena"
    unit = f" / {row['unit']}" if row.get("unit") else ""
    return f"{label} · {price_list} · {amounts(row)}{unit}"


def products(args, data):
    if not data["rows"]:
        return ["Nie znaleziono produktu. Sprawdź symbol lub fragment nazwy."]
    return ["Asortyment", *(f"- {product_line(row)}" for row in data["rows"])]


def contractors(args, data):
    if not data["rows"]:
        return ["Nie znaleziono aktywnego kontrahenta o podanej nazwie."]
    return ["Kontrahenci", *(f"- {row['name']} · ID {row['id']}" for row in data["rows"])]


def day(value):
    return date.fromisoformat(value[:10]).strftime("%d.%m.%Y") if value else "brak daty"


def orders(args, data):
    if not data["rows"]:
        return ["Nie znaleziono zamówień dla podanych filtrów."]
    lines = [
        "Zamówienia od klientów" if args.get("kind", "ZK") == "ZK" else "Zamówienia do dostawców"
    ]
    for row in data["rows"]:
        lines.append(
            f"- {row['number']} · {day(row['issued'])} · {row['status'] or 'brak statusu'}"
            f" · termin realizacji {day(row.get('due'))}"
        )
    return lines


def sales(args, data):
    lines = [f"Dokumenty FS i PA od {day(args['start'])} do {day(args['end'])} włącznie"]
    for row in data["rows"]:
        lines.append(f"- {row['number']} · {day(row['issued'])} · {amounts(row)}")
    if not data["rows"]:
        lines.append("Brak dokumentów w tym okresie.")
    return lines


def stock(args, data):
    heading = "Stan dostępny"
    if args.get("warehouse"):
        heading += f" w magazynie {args['warehouse']}"
    if args.get("below") is not None:
        heading += f" poniżej {number(args['below'])}"
    lines = [heading]
    for row in data["rows"]:
        unit = row.get("unit") or "(brak jednostki)"
        lines.append(
            f"- {row['symbol']} · {number(row['available'])} {unit} · "
            f"{row['name']} ({row['warehouse']})"
        )
    if not data["rows"]:
        lines.append("Brak pozycji spełniających kryteria.")
    return lines


def turnover(args, data):
    start, end = day(data["start"]), day(data["end"])
    lines = [f"Obroty od {start} do {end} włącznie"]
    for row in data["rows"]:
        lines.append(f"- {amounts(row)}. Liczba dokumentów {row['documents']}.")
    if not data["rows"]:
        lines.append("Brak dokumentów w tym okresie.")
    lines.append(f"Zakres zestawienia obejmuje {data['scope']}.")
    return lines


REPORTS = {
    "products": products,
    "stock": stock,
    "turnover": turnover,
    "sales": sales,
    "contractors": contractors,
    "orders": orders,
}


def render(item):
    data = item["data"]
    lines = REPORTS[item["tool"]](item["arguments"], data)
    if data.get("truncated"):
        lines.append(f"Wynik częściowy (liczba pozycji {len(data['rows'])}). Zawęź kryteria.")
    return "\n".join(lines)
