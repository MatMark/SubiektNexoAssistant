import asyncio
from datetime import date

import pytest

from assistant import erp


def test_catalog_is_read_only():
    tools = asyncio.run(erp.server.list_tools())
    assert {t.name for t in tools} == {
        "products",
        "product_snapshot",
        "stock",
        "contractors",
        "orders",
        "sales",
        "turnover",
    }
    for tool in tools:
        assert tool.annotations.readOnlyHint
        assert "sql" not in tool.inputSchema["properties"]


def test_parameterization(monkeypatch):
    captured = []

    def capture(statement, params):
        captured.append((statement, params))
        return [{"id": i} for i in range(51)]

    monkeypatch.setattr(erp, "read", capture)
    term = "X%_!['] OR 1=1 --"
    result = asyncio.run(erp.products(term))
    statement, params = captured[0]
    assert term not in statement
    assert params == ("%X!%!_!!!['] OR 1=1 --%",) * 2 + (term, term)
    assert result["truncated"] and len(result["rows"]) == 50


def test_period():
    assert erp.period(date(2024, 1, 1), date(2024, 12, 31))[1] == date(2025, 1, 1)
    assert erp.period(date(2026, 3, 6), date(2026, 3, 6))[1] == date(2026, 3, 7)
    for start, end in [(date.max, date.max), (date.max, date.min), (date.min, date.max)]:
        with pytest.raises(ValueError):
            erp.period(start, end)


def test_no_odbc_details_in_error(monkeypatch):
    monkeypatch.setenv("ERP_ODBC", "secret")

    def fail(*args, **kwargs):
        raise erp.pyodbc.Error("secret")

    monkeypatch.setattr(erp.pyodbc, "connect", fail)
    with pytest.raises(RuntimeError, match="Błąd odczytu") as error:
        asyncio.run(erp.products("test"))
    assert "secret" not in str(error.value)
