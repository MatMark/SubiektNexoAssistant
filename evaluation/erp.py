"""Pomiar od pytania w FastAPI przez lokalny LLM i MCP do kopii demonstracyjnej nexo."""

import os
import re
import secrets
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from assistant.api import app
from assistant.windows import configure_local

CASES = {
    "products": "Jaki symbol ma produkt o nazwie „Balsam do ciała nawilżający 200 ml”?",
    "stock": "Które produkty w magazynie MAG mają dostępne mniej niż 50 sztuk? Podaj symbole i ilości.",
    "turnover": "Jakie były obroty netto i brutto za marzec 2026? Podaj też liczbę dokumentów.",
}
EXPECTED_STOCK = {"ZESO20": 18, "OPKSK": 38, "OPKKR": 40}


def correct_data(tool, evidence):
    data = evidence["data"]
    rows = data.get("rows", [])
    args = evidence["arguments"]
    if data.get("truncated"):
        return False
    if tool == "products":
        return [r["symbol"] for r in rows] == ["BANAW200"]
    if tool == "stock":
        return (
            args.get("warehouse") == "MAG"
            and args.get("below") == 50
            and len(rows) == 3
            and all(r["warehouse"] == "MAG" for r in rows)
            and {r["symbol"]: Decimal(r["available"]) for r in rows} == EXPECTED_STOCK
        )
    return (
        args == {"start": "2026-03-01", "end": "2026-03-31"}
        and len(rows) == 1
        and rows[0]["currency"] == "PLN"
        and rows[0]["documents"] == 12
        and Decimal(rows[0]["net"]) == Decimal("34493.79")
        and Decimal(rows[0]["gross"]) == Decimal("38560.39")
    )


def correct_text(tool, answer):
    text = answer.upper().replace("*", "").replace(",", ".")
    if tool == "products":
        return bool(re.search(r"\bBANAW200\b", text))
    if tool == "stock":
        return all(
            re.search(
                rf"\b{symbol}\b(?:(?!ZESO20|OPKSK|OPKKR)[^\n]){{0,100}}?\b{amount}(?:\.0+)?\b(?!\.\d)",
                text,
            )
            for symbol, amount in EXPECTED_STOCK.items()
        )
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\.)", "", text)
    if not re.search(r"\b12\b", text) or not re.search(r"\b(?:PLN|ZŁ)\b", text):
        return False
    labels = re.findall(r"\b(?:NETTO|BRUTTO)\b", text)
    amounts = re.findall(r"\b(34493\.79|38560\.39)0*\b", text)
    return len(labels) == len(amounts) == 2 and dict(zip(labels, amounts)) == {
        "NETTO": "34493.79",
        "BRUTTO": "38560.39",
    }


def run(client, headers):
    score = 0
    for tool, question in CASES.items():
        response = client.post("/api/chat", json={"question": question}, headers=headers)
        if response.status_code != 200:
            print(tool, response.status_code, response.json()["detail"])
            continue
        result = response.json()
        calls = result["evidence"]
        selected = len(calls) == 1 and calls[0]["tool"] == tool
        data = selected and correct_data(tool, calls[0])
        answer = correct_text(tool, result["answer"])
        score += int(data and answer)
        print(tool, "narzędzie", selected, "dane", data, "tekst", answer)
        print([(c["tool"], c["arguments"]) for c in calls])
        print(result["answer"], flush=True)
    print(f"Poprawne przypadki: {score}/{len(CASES)}")
    return score == len(CASES)


def main():
    if not os.getenv("DEMO_ODBC"):
        raise SystemExit("Ustaw DEMO_ODBC dla kopii demonstracyjnej.")
    configure_local()
    token = secrets.token_hex(32)
    with TemporaryDirectory() as folder:
        os.environ.update(
            ERP_ODBC=os.environ["DEMO_ODBC"],
            API_TOKEN=token,
            DOCS_TOKEN=secrets.token_hex(32),
            STATE_DB=str(Path(folder) / "test.sqlite"),
        )
        with TestClient(app) as client:
            return run(client, {"Authorization": f"Bearer {token}"})


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
