"""Test integracyjny na wskazanej kopii demo, bez przekazywania danych do LLM."""

import asyncio
import os
import sys
from decimal import Decimal

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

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
