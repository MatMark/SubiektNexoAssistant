import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from assistant import orchestrator as llm
from assistant.api import app

OPERATOR = {"Authorization": "Bearer " + "x" * 48}
DOCS = {"Authorization": "Bearer " + "y" * 48}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SFERA_WRITES", "0")
    monkeypatch.setenv("API_TOKEN", "x" * 48)
    monkeypatch.setenv("DOCS_TOKEN", "y" * 48)
    monkeypatch.setenv("STATE_DB", str(tmp_path / "chat.sqlite"))

    @asynccontextmanager
    async def session(service):
        tools = [
            SimpleNamespace(
                name=name,
                description="test",
                inputSchema={
                    "type": "object",
                    "properties": {
                        key: {"type": "string"} for key in ("term", "kind", "start", "end")
                    },
                },
                annotations=SimpleNamespace(readOnlyHint=name != "sales_write"),
            )
            for name in (
                "products",
                "stock",
                "turnover",
                "search_docs",
                "sql",
                "orders",
                "contractors",
                "sales",
                "sales_write",
                "product_snapshot",
            )
        ]
        yield SimpleNamespace(list_tools=AsyncMock(return_value=SimpleNamespace(tools=tools)))

    monkeypatch.setattr(llm, "session", session)
    with TestClient(app) as http:
        yield http


def call(name="products", **args):
    return {
        "tool_calls": [
            {
                "id": "abc",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ]
    }


def test_auth_and_validation(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=DOCS).json() == {"role": "docs", "can_rename": False}
    assert client.get("/api/audit", headers=DOCS).status_code == 403
    assert client.get("/api/audit", headers=OPERATOR).json() == []
    for data in ({"question": " "}, {"question": "x" * 1501}, {"question": "a", "sql": "x"}):
        assert client.post("/api/chat", json=data, headers=OPERATOR).status_code == 422


@pytest.mark.parametrize(
    ("headers", "message"),
    [
        (DOCS, call()),
        (OPERATOR, call("sales_write")),
        (OPERATOR, call("product_snapshot")),
        (OPERATOR, call("rename_product")),
        (OPERATOR, call("sql")),
        (OPERATOR, call("products", sql="SELECT 1")),
        (OPERATOR, call("products", term=233)),
        (OPERATOR, {"tool_calls": call()["tool_calls"] + call("sql")["tool_calls"]}),
        (OPERATOR, {"tool_calls": call()["tool_calls"] * 4}),
    ],
)
def test_denied_before_execution(client, monkeypatch, headers, message):
    monkeypatch.setattr(llm, "complete", AsyncMock(return_value=message))
    invoke = AsyncMock()
    monkeypatch.setattr(llm, "invoke", invoke)
    response = client.post("/api/chat", json={"question": "prywatne"}, headers=headers)
    assert response.status_code == 502
    invoke.assert_not_awaited()
    audit = client.get("/api/audit", headers=OPERATOR).json()
    assert audit[0]["event"] == "failed"
    assert "prywatne" not in str(audit)


def test_conversation_isolation_and_audit(client, monkeypatch):
    model = AsyncMock(side_effect=[call(term="ABC"), {"content": "Podaj datę."}])
    monkeypatch.setattr(llm, "complete", model)
    data = {"rows": [{"id": 1, "symbol": "ABC", "name": "Testowa nazwa"}]}
    monkeypatch.setattr(llm, "invoke", AsyncMock(return_value=data))
    response = client.post("/api/chat", json={"question": "Produkt ABC"}, headers=OPERATOR)
    item = response.json()
    assert item["evidence"][0]["data"] == data
    model.assert_awaited_once()
    assert "Testowa nazwa" in item["answer"]
    cid = item["conversation_id"]
    path = f"/api/conversations/{cid}"
    assert client.get(path, headers=DOCS).status_code == 404
    assert client.get("/api/conversations", headers=DOCS).json() == []
    followup = {"conversation_id": cid, "question": "A sprzedaż?"}
    assert client.post("/api/chat", json=followup, headers=DOCS).status_code == 404
    assert client.post("/api/chat", json=followup, headers=OPERATOR).status_code == 200
    context = model.await_args.args[0][-2]["content"]
    assert json.loads(context)["symbol_produktu"] == "ABC"
    assert "Testowa nazwa" not in context
    assert len(client.get(path, headers=OPERATOR).json()) == 2
    assert client.get("/api/conversations", headers=OPERATOR).json()[0]["title"] == "Produkt ABC"
    audit = client.get("/api/audit", headers=OPERATOR).json()
    assert audit[1]["tools"] == "products"
    assert "ABC" not in str(audit)


@pytest.mark.parametrize(("owner", "other"), [(OPERATOR, DOCS), (DOCS, OPERATOR)])
def test_delete_conversation(client, monkeypatch, owner, other):
    monkeypatch.setattr(llm, "complete", AsyncMock(return_value={"content": "Odpowiedź"}))
    data = {"question": "Prywatne pytanie"}
    cid = client.post("/api/chat", json=data, headers=owner).json()["conversation_id"]
    path = f"/api/conversations/{cid}"
    followup = {**data, "conversation_id": cid}
    assert client.post("/api/chat", json=followup, headers=owner).status_code == 200
    kept = client.post("/api/chat", json=data, headers=owner).json()["conversation_id"]
    assert client.delete(path).status_code == 401
    assert client.delete(path, headers=other).status_code == 404
    assert len(client.get(path, headers=owner).json()) == 2
    response = client.delete(path, headers=owner)
    assert response.status_code == 204 and not response.content
    assert client.delete(path, headers=owner).status_code == 404
    assert client.get(path, headers=owner).status_code == 404
    assert client.post("/api/chat", json=followup, headers=owner).status_code == 404
    remaining = client.get("/api/conversations", headers=owner).json()
    assert [c["id"] for c in remaining] == [kept]
    audit = client.get("/api/audit", headers=OPERATOR).json()
    assert [e["event"] for e in audit if e["conversation"] == cid] == [
        "deleted",
        "answered",
        "answered",
    ]
    assert "Prywatne" not in str(audit)


def test_late_answer_cannot_restore_deleted_conversation(client, monkeypatch):
    monkeypatch.setattr(llm, "complete", AsyncMock(return_value={"content": "Początek"}))
    data = {"question": "Pytanie"}
    cid = client.post("/api/chat", json=data, headers=DOCS).json()["conversation_id"]

    async def delayed_answer(*args):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as second_tab:
            deleted = await second_tab.delete(f"/api/conversations/{cid}", headers=DOCS)
            assert deleted.status_code == 204
        return {"content": "Spóźniona odpowiedź"}

    monkeypatch.setattr(llm, "complete", delayed_answer)
    response = client.post("/api/chat", json={**data, "conversation_id": cid}, headers=DOCS)
    assert response.status_code == 404
    assert client.get("/api/conversations", headers=DOCS).json() == []


def test_typed_rename_disabled_or_wrong_role(client, monkeypatch):
    invoke = AsyncMock(return_value={"rows": [{"id": 9, "symbol": "PEFLEUR15", "name": "Fleur"}]})
    monkeypatch.setattr(llm, "invoke", invoke)
    question = "Zmień nazwę produktu PEFLEUR15 na „Pefleur 15 test”"
    for token, source in [(DOCS, "auto"), (OPERATOR, "knowledge")]:
        r = client.post("/api/chat", headers=token, json={"question": question, "source": source})
        assert r.json()["evidence"] == []
    invoke.assert_not_awaited()
    result = client.post("/api/chat", headers=OPERATOR, json={"question": question}).json()
    assert "SFERA_WRITES" in result["answer"]
    assert "suggested_name" not in result["evidence"][0]
    invoke.assert_awaited_once_with("products", {"term": "PEFLEUR15"})


@pytest.mark.parametrize("source", ["auto", "erp"])
def test_no_tool_no_business_claims(client, monkeypatch, source):
    fake = "Produkt kosztuje 14,90 zł. Kategoria Kosmetyki. Sprawdzono w nexo."
    monkeypatch.setattr(llm, "complete", AsyncMock(return_value={"content": fake}))
    response = client.post(
        "/api/chat", headers=OPERATOR, json={"question": "Podaj dane tych perfum", "source": source}
    ).json()
    assert "Nie pobrano" in response["answer"]
    assert response["evidence"] == []
    history = client.get("/api/conversations/" + response["conversation_id"], headers=OPERATOR)
    assert fake not in history.text


@pytest.mark.parametrize("question", ["Ile kosztują perfumy?", "Pokaż ceny perfum w tabeli"])
def test_wrong_source_cannot_provide_erp_facts(client, monkeypatch, question):
    complete = AsyncMock(return_value=call("search_docs", term="kosmetyki"))
    monkeypatch.setattr(llm, "complete", complete)
    invoke = AsyncMock()
    monkeypatch.setattr(llm, "invoke", invoke)
    r = client.post("/api/chat", headers=OPERATOR, json={"question": question})
    assert "Nie pobrano" in r.json()["answer"]
    invoke.assert_not_awaited()


def test_allowlisted_tool_still_requires_readonly_hint(client, monkeypatch):
    monkeypatch.setattr(llm, "ERP", llm.ERP | {"sales_write"})
    complete = AsyncMock(return_value=call("sales_write"))
    monkeypatch.setattr(llm, "complete", complete)
    invoke = AsyncMock()
    monkeypatch.setattr(llm, "invoke", invoke)
    response = client.post("/api/chat", headers=OPERATOR, json={"question": "Sprzedaż"})
    assert response.status_code == 502
    assert "sales_write" not in complete.await_args.args[1]
    invoke.assert_not_awaited()


def test_no_evidence_no_documentation_answer(client, monkeypatch):
    complete = AsyncMock(return_value=call("search_docs", term="test"))
    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(llm, "invoke", AsyncMock(return_value={"results": []}))
    result = client.post("/api/chat", headers=DOCS, json={"question": "Jak działa nexo?"}).json()
    assert "Nie znaleziono" in result["answer"]
    complete.assert_awaited_once()


def test_product_prices_always_refetched(client, monkeypatch):
    model = AsyncMock(
        return_value={**call(term="Fleur"), "content": "14,90 PLN, kategoria Kosmetyki"}
    )
    monkeypatch.setattr(llm, "complete", model)
    row = {
        "id": 9,
        "symbol": "PEFLEUR15",
        "name": "Fleur",
        "currency": "PLN",
        "net": "52",
        "gross": "63.96",
    }
    invoke = AsyncMock(
        side_effect=[{"rows": [row]}, {"rows": [{**row, "gross": "70"}]}, {"rows": []}]
    )
    monkeypatch.setattr(llm, "invoke", invoke)
    first = client.post(
        "/api/chat", headers=OPERATOR, json={"question": "Pokaż ceny i kategorię perfum Fleur"}
    ).json()
    assert "63,96 PLN" in first["answer"] and "nie zawiera kategorii" in first["answer"]
    assert "14,90" not in first["answer"] and "Kosmetyki" not in first["answer"]
    for wanted in ("70,00 PLN", "Nie znaleziono"):
        result = client.post(
            "/api/chat",
            headers=OPERATOR,
            json={"question": "A cena brutto?", "conversation_id": first["conversation_id"]},
        ).json()
        assert wanted in result["answer"] and "63,96" not in result["answer"]
    assert invoke.await_count == 3
    model.assert_awaited_once()


def test_mixed_results_do_not_send_erp_to_generation(client, monkeypatch):
    calls = (
        call("products", term="XYZ")["tool_calls"] + call("search_docs", term="SDK")["tool_calls"]
    )
    complete = AsyncMock(return_value={"tool_calls": calls, "content": "Zmyślona cena"})
    monkeypatch.setattr(llm, "complete", complete)
    rows = [{"id": i, "symbol": f"X{i}", "name": f"Produkt {i}"} for i in range(12)]
    monkeypatch.setattr(
        llm,
        "invoke",
        AsyncMock(
            side_effect=[
                {"rows": rows},
                {"results": [{"passage": "tabela", "source": "SDK", "document": "XYZ"}]},
            ]
        ),
    )
    result = client.post(
        "/api/chat", headers=OPERATOR, json={"question": "Produkt XYZ i jego opis w SDK"}
    ).json()
    assert "Produkt 11" in result["answer"] and "Zmyślona" not in result["answer"]
    assert len(result["evidence"]) == 2 and len(result["evidence"][0]["data"]["rows"]) == 12
    complete.assert_awaited_once()


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("knowledge", {"search_docs"}),
        ("erp", {"stock", "products", "turnover", "contractors", "sales", "orders"}),
    ],
)
def test_operator_can_limit_sources(client, monkeypatch, source, expected):
    complete = AsyncMock(return_value={"content": "Podaj szczegóły."})
    monkeypatch.setattr(llm, "complete", complete)
    data = {"question": "Pytanie", "source": source}
    assert client.post("/api/chat", json=data, headers=OPERATOR).status_code == 200
    assert set(complete.await_args.args[1]) == expected


def test_source_does_not_grant_extra_rights(client, monkeypatch):
    complete = AsyncMock()
    monkeypatch.setattr(llm, "complete", complete)
    for source, status in (("erp", 403), ("custom", 422)):
        data = {"question": "Pytanie", "source": source}
        assert client.post("/api/chat", json=data, headers=DOCS).status_code == status
    complete.assert_not_awaited()


def test_docs_only_and_persistent_history(client, monkeypatch):
    complete = AsyncMock(side_effect=[call("search_docs", term="XYZ"), {"content": "XYZ"}])
    monkeypatch.setattr(llm, "complete", complete)
    source = {"results": [{"source": "SDK#1", "document": "XYZ", "passage": "opis"}]}
    monkeypatch.setattr(llm, "invoke", AsyncMock(return_value=source))
    result = client.post("/api/chat", json={"question": "XYZ"}, headers=DOCS).json()
    assert set(complete.await_args_list[0].args[1]) == {"search_docs"}
    assert result["evidence"][0]["data"] == source
    with TestClient(app) as reopened:
        path = "/api/conversations/" + result["conversation_id"]
        assert reopened.get(path, headers=DOCS).json()[0]["answer"] == "XYZ"
        assert reopened.get(path, headers=OPERATOR).status_code == 404


def test_internal_failure_is_not_exposed(client, monkeypatch, caplog):
    monkeypatch.setattr(llm, "complete", AsyncMock(side_effect=RuntimeError("sekret")))
    response = client.post("/api/chat", json={"question": "XYZ"}, headers=DOCS)
    assert response.status_code == 502
    assert "sekret" not in response.text + caplog.text
    assert client.get("/api/conversations", headers=DOCS).json() == []


def test_setup_fails_closed(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "a" * 40)
    monkeypatch.setenv("DOCS_TOKEN", "a" * 40)
    with pytest.raises(RuntimeError), TestClient(app):
        pass


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        (
            "products",
            {"rows": [{"id": 1, "name": "Próbny", "symbol": "AB", "net": None, "gross": None}]},
            ["AB", "Próbny", "Brak ceny"],
        ),
        ("products", {"rows": []}, ["Nie znaleziono produktu"]),
        ("contractors", {"rows": [{"id": 14, "name": "Market"}]}, ["Market", "ID 14"]),
        ("contractors", {"rows": []}, ["Nie znaleziono aktywnego kontrahenta"]),
        (
            "orders",
            {
                "rows": [
                    {
                        "number": "ZK 6",
                        "issued": "2026-03-01T00:00:00",
                        "status": "W realizacji",
                        "due": None,
                    }
                ]
            },
            ["ZK 6", "01.03.2026", "W realizacji", "brak daty"],
        ),
        ("orders", {"rows": []}, ["Nie znaleziono zamówień"]),
        (
            "sales",
            {
                "rows": [
                    {
                        "number": "FS 2",
                        "issued": "2026-03-17",
                        "currency": "PLN",
                        "net": "0",
                        "gross": "12.45",
                    }
                ]
            },
            ["FS 2", "17.03.2026", "0,00 PLN", "12,45 PLN"],
        ),
        ("sales", {"rows": []}, ["Brak dokumentów"]),
        (
            "stock",
            {
                "rows": [
                    {
                        "symbol": "A",
                        "name": "Bal",
                        "available": "2.500000",
                        "unit": "m",
                        "warehouse": "MAG",
                    },
                    {
                        "symbol": "B",
                        "name": "Klej",
                        "available": "0.000000",
                        "unit": "kg",
                        "warehouse": "OUT",
                    },
                ],
                "truncated": True,
            },
            ["A · 2,5 m", "B · 0 kg", "Wynik częściowy (liczba pozycji 2)"],
        ),
        ("stock", {"rows": [], "truncated": False}, ["Brak pozycji"]),
        (
            "turnover",
            {
                "start": "2026-03-01",
                "end": "2026-03-31",
                "scope": "FS + PA",
                "rows": [
                    {"currency": "PLN", "net": "1234.100", "gross": "1423.123", "documents": 2},
                    {"currency": "EUR", "net": "5", "gross": "6", "documents": 1},
                ],
                "truncated": False,
            },
            ["01.03.2026", "31.03.2026", "1 234,10 PLN", "1 423,123 PLN", "5,00 EUR", "FS + PA"],
        ),
    ],
)
def test_reports_do_not_regenerate_values(client, monkeypatch, name, data, expected):
    args = {"start": "2026-03-01", "end": "2026-03-31"} if name == "sales" else {}
    complete = AsyncMock(return_value={**call(name, **args), "content": "Zmyślona odpowiedź"})
    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(llm, "invoke", AsyncMock(return_value=data))
    response = client.post("/api/chat", json={"question": "Raport"}, headers=OPERATOR)
    assert response.status_code == 200
    assert all(term in response.json()["answer"] for term in expected)
    assert "Zmyślona" not in response.json()["answer"]
    complete.assert_awaited_once()
