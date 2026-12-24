"""Test integracyjny na wskazanej kopii demo, bez przekazywania danych do LLM."""

import asyncio
import os
import sys
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from assistant.api import app

pytestmark = pytest.mark.skipif(not os.getenv("DEMO_ODBC"), reason="Brak DEMO_ODBC")

CASES = [
    ("products", {"term": "Balsam do ciała nawilżający"}),
    ("stock", {"warehouse": "MAG", "below": 50}),
    ("turnover", {"start": "2026-03-01", "end": "2026-03-31"}),
]


async def run_checks():
    process = StdioServerParameters(
        command=sys.executable,
        args=["-m", "assistant.erp"],
        env={"ERP_ODBC": os.environ["DEMO_ODBC"]},
    )
    async with stdio_client(process) as streams, ClientSession(*streams) as client:
        await client.initialize()
        results = []
        for name, args in CASES + [
            ("orders", {}),
            ("contractors", {"term": "a"}),
            ("sales", CASES[2][1]),
            ("product_snapshot", {"product_id": 100000}),
        ]:
            result = await client.call_tool(name, args)
            assert not result.isError, name
            results.append(result.structuredContent)
        return results


@pytest.fixture(scope="module")
def demo():
    return asyncio.run(run_checks())


def test_product(demo):
    assert [r["symbol"] for r in demo[0]["rows"]] == ["BANAW200"]
    assert Decimal(demo[0]["rows"][0]["net"]) > 0


def test_snapshot(demo):
    (row,) = demo[6]["rows"]
    assert row["symbol"] == "BANAW200"
    assert row["old_name"] == demo[0]["rows"][0]["name"]
    assert row["server"] and row["database"]
    assert len(bytes.fromhex(row["version"])) == 8


def test_preview_cancel_only(demo, tmp_path, monkeypatch):
    """Odczyt przez MCP, podgląd w tymczasowej bazie FastAPI. Bez adaptera i bez zatwierdzenia."""
    row = demo[6]["rows"][0]
    for key, value in {
        "STATE_DB": str(tmp_path / "demo.sqlite"),
        "API_TOKEN": "a" * 48,
        "DOCS_TOKEN": "b" * 48,
        "SFERA_TOKEN": "c" * 48,
        "SFERA_SERVER": row["server"],
        "SFERA_DATABASE": row["database"],
        "SFERA_WRITES": "1",
        "ERP_TRANSPORT": "stdio",
        "ERP_ODBC": os.environ["DEMO_ODBC"],
    }.items():
        monkeypatch.setenv(key, value)
    with TestClient(app, headers={"Authorization": "Bearer " + "a" * 48}) as client:
        body = {key: row[key] for key in ["product_id", "symbol", "old_name"]}
        result = client.post("/api/renames", json={**body, "new_name": "Podgląd testowy"})
        assert result.status_code == 200 and result.json()["status"] == "preview"
        decision = client.post(
            "/api/renames/" + result.json()["id"] + "/decision", json={"approve": False}
        )
        assert decision.json()["status"] == "cancelled"


def test_stock(demo):
    assert not demo[1]["truncated"]
    assert all(r["unit"] for r in demo[1]["rows"])
    assert [(r["symbol"], Decimal(r["available"])) for r in demo[1]["rows"]] == [
        ("ZESO20", 18),
        ("OPKSK", 38),
        ("OPKKR", 40),
    ]


def test_turnover(demo):
    assert len(demo[2]["rows"]) == 1
    row = demo[2]["rows"][0]
    assert (row["currency"], row["documents"]) == ("PLN", 12)
    assert Decimal(row["net"]) == Decimal("34493.79")
    assert Decimal(row["gross"]) == Decimal("38560.39")
    assert sum(Decimal(r["net"]) for r in demo[5]["rows"]) == Decimal(row["net"])


def test_other_tools(demo):
    assert demo[3]["rows"][0]["status"]
    assert demo[4]["rows"][0]["name"]
    assert len(demo[5]["rows"]) == 12
