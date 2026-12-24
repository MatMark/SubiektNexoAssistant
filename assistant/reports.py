"""Stany i obroty prezentujemy z wartości źródłowych bez ponownego generowania przez LLM."""

from datetime import date
from decimal import Decimal


def number(value, minimum=0):
    whole, _, digits = format(Decimal(str(value)), ",f").partition(".")
    digits = digits.rstrip("0").ljust(minimum, "0")
    return whole.replace(",", " ") + ("," + digits if digits else "")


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
    start, end = [date.fromisoformat(data[key]).strftime("%d.%m.%Y") for key in ("start", "end")]
    lines = [f"Obroty od {start} do {end} włącznie"]
    for row in data["rows"]:
        currency = row["currency"]
        lines.append(
            f"- Netto {number(row['net'], 2)} {currency}, brutto {number(row['gross'], 2)} "
            f"{currency}. Liczba dokumentów {row['documents']}."
        )
    if not data["rows"]:
        lines.append("Brak dokumentów w tym okresie.")
    lines.append(f"Zakres zestawienia obejmuje {data['scope']}.")
    return lines


REPORTS = {"stock": stock, "turnover": turnover}


def render(item):
    data = item["data"]
    lines = REPORTS[item["tool"]](item["arguments"], data)
    if data["truncated"]:
        lines.append(f"Wynik częściowy (liczba pozycji {len(data['rows'])}). Zawęź kryteria.")
    return "\n".join(lines)
