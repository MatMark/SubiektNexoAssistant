from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from assistant import orchestrator, product_chat
from assistant.api import app

OP = {"Authorization": "Bearer " + "x" * 48}
DOCS = {"Authorization": "Bearer " + "y" * 48}
WORKER = {"Authorization": "Bearer " + "z" * 48}
TARGET = {"server": "test", "database": "Nexo_Demo"}
PRODUCT = {"product_id": 1, "symbol": "B1", "old_name": "Balsam"}
DRAFT = {**PRODUCT, "new_name": "Balsam 200 ml"}
SNAPSHOT = {**PRODUCT, **TARGET, "version": "0000000000000001"}


@pytest.fixture
def configured(tmp_path, monkeypatch):
    for name, value in {
        "STATE_DB": str(tmp_path / "test.sqlite"),
        "API_TOKEN": "x" * 48,
        "DOCS_TOKEN": "y" * 48,
        "SFERA_WRITES": "1",
        "SFERA_TOKEN": "z" * 48,
        "SFERA_SERVER": TARGET["server"],
        "SFERA_DATABASE": TARGET["database"],
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(orchestrator, "invoke", AsyncMock(return_value={"rows": [SNAPSHOT]}))


@pytest.fixture
def client(configured):
    with TestClient(app) as http:
        yield http


def draft(client):
    response = client.post("/api/renames", json=DRAFT, headers=OP)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "preview"
    assert "owner" not in data and "version" not in data
    assert data["new_name"] == DRAFT["new_name"]
    return "/api/renames/" + data["id"]


def take(client):
    return client.post("/api/sfera/claim", json=TARGET, headers=WORKER).json()


def decide(client, path, approve=True):
    return client.post(path + "/decision", json={"approve": approve}, headers=OP)


def test_lifecycle_and_audit(client):
    path = draft(client)
    assert take(client) is None
    assert (
        client.post(
            path + "/decision", json={"approve": True, "new_name": "inna"}, headers=OP
        ).status_code
        == 422
    )
    assert decide(client, path).status_code == 200
    assert decide(client, path).status_code == 409
    job = take(client)
    assert job["version"] == SNAPSHOT["version"]
    assert job["new_name"] == DRAFT["new_name"]
    assert take(client) is None
    url = f"/api/sfera/{job['id']}/result"
    assert client.post(url, headers=OP, json={"status": "saved"}).status_code == 403
    assert client.post(url, headers=WORKER, json={"status": "saved"}).status_code == 200
    assert client.post(url, headers=WORKER, json={"status": "rejected"}).status_code == 409
    assert client.get(path, headers=OP).json()["status"] == "saved"
    events = client.get("/api/audit", headers=OP).json()
    assert [r["event"] for r in events] == ["saved", "running", "approved", "preview"]
    assert "Balsam" not in str(events)


def test_adapter_seen_only_for_correct_target(client, monkeypatch):
    path = draft(client)
    assert not client.get(path, headers=OP).json()["adapter_seen"]
    client.post("/api/sfera/claim", headers=WORKER, json={**TARGET, "database": "inna"})
    assert not client.get(path, headers=OP).json()["adapter_seen"]
    assert take(client) is None
    assert client.get(path, headers=OP).json()["adapter_seen"]
    monkeypatch.setattr(app.state, "last_poll", app.state.last_poll - 16)
    assert not client.get(path, headers=OP).json()["adapter_seen"]


def test_chat_rename_suggestion_then_preview_and_cancel(client, monkeypatch):
    product = {
        "id": 1,
        "symbol": "B1",
        "name": "Balsam",
        "currency": "PLN",
        "net": "52",
        "gross": "63.96",
    }
    invoke = AsyncMock(side_effect=[{"rows": [product]}, {"rows": [product]}, {"rows": [SNAPSHOT]}])
    monkeypatch.setattr(orchestrator, "invoke", invoke)
    first = client.post("/api/chat", json={"question": "B1"}, headers=OP).json()
    assert "63,96 PLN" in first["answer"]
    result = client.post(
        "/api/chat",
        headers=OP,
        json={
            "question": 'Zmień jego nazwę na "Balsam 200 ml"',
            "conversation_id": first["conversation_id"],
        },
    ).json()
    item = result["evidence"][0]
    assert item["suggested_name"] == DRAFT["new_name"]
    assert item["data"]["rows"] == [product]
    assert [call.args for call in invoke.await_args_list] == [("products", {"term": "B1"})] * 2
    with app.state.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM renames").fetchone()[0] == 0
    assert decide(client, draft(client), False).json()["status"] == "cancelled"
    assert take(client) is None


def test_rename_requires_identifiable_product():
    cmd = "Zmień jego nazwę na „Pefleur 15 test”"
    row = {"id": 9, "symbol": "PEFLEUR15", "name": "Fleur"}
    legacy = [{"question": "PEFLEUR15", "answer": "Błędna nazwa", "evidence": []}]
    lookup = product_chat.parse(cmd, legacy)
    assert lookup == product_chat.parse("Zmień nazwę produktu PEFLEUR15 na Pefleur 15 test", [])
    assert lookup.name == "Pefleur 15 test" and lookup.symbol == row["symbol"]
    assert not product_chat.parse(cmd, []).symbol
    data = {"rows": [row, {**row, "id": 91}]}
    multiple = [{"question": "Pokaż dane", "evidence": [{"tool": "products", "data": data}]}]
    assert not product_chat.parse(cmd, multiple).symbol
    for candidate in (
        data,
        {"rows": []},
        {"rows": [row], "truncated": True},
        {"rows": [{**row, "symbol": "PEFLEUR150"}]},
    ):
        assert "suggested_name" not in product_chat.reply(lookup, candidate, True)["evidence"][0]
    result = product_chat.reply(
        product_chat.Lookup("PEFLEUR15", True, "Test", 10), {"rows": [row]}, True
    )
    assert "suggested_name" not in result["evidence"][0]


def test_denied(client):
    assert client.get("/api/me", headers=OP).json()["can_rename"]
    for token in (DOCS, WORKER):
        assert client.post("/api/renames", json=DRAFT, headers=token).status_code in (401, 403)
    for token in (OP, DOCS):
        assert client.post("/api/sfera/claim", json=TARGET, headers=token).status_code == 403
    path = draft(client)
    assert client.get(path, headers=DOCS).status_code == 403
    assert client.post(path + "/decision", json={"approve": True}, headers=DOCS).status_code == 403
    assert (
        client.post(
            "/api/sfera/claim", json=dict(TARGET, server="inny"), headers=WORKER
        ).status_code
        == 409
    )
    assert take(client) is None


def test_disabled_and_separate_credentials(configured, monkeypatch):
    monkeypatch.setenv("SFERA_WRITES", "0")
    with TestClient(app) as http:
        assert http.post("/api/renames", json=DRAFT, headers=OP).status_code == 403
        assert http.post("/api/sfera/claim", json=TARGET, headers=WORKER).status_code == 403
    monkeypatch.setenv("SFERA_WRITES", "1")
    monkeypatch.setenv("SFERA_TOKEN", "x" * 48)
    with pytest.raises(RuntimeError), TestClient(app):
        pass


@pytest.mark.parametrize(
    "modification",
    [{"old_name": "inna"}, {"symbol": "inny"}, {"server": "inny"}, {"database": "inna"}],
)
def test_wrong_product_or_target(client, monkeypatch, modification):
    monkeypatch.setattr(
        orchestrator, "invoke", AsyncMock(return_value={"rows": [{**SNAPSHOT, **modification}]})
    )
    assert client.post("/api/renames", json=DRAFT, headers=OP).status_code == 409
    assert take(client) is None


@pytest.mark.parametrize("name", ["Balsam", "", " X ", "a\nb", "X" * 256, "a\u202eb"])
def test_name_validation(client, name):
    assert (
        client.post("/api/renames", json=dict(DRAFT, new_name=name), headers=OP).status_code == 422
    )


def test_cancel_is_final(client):
    path = draft(client)
    assert decide(client, path, False).json()["status"] == "cancelled"
    assert decide(client, path).status_code == 409
    assert take(client) is None


def test_invalid_version_is_not_queued(client, monkeypatch):
    bad = {**SNAPSHOT, "version": "bad"}
    monkeypatch.setattr(orchestrator, "invoke", AsyncMock(return_value={"rows": [bad]}))
    assert client.post("/api/renames", json=DRAFT, headers=OP).status_code == 502
    assert take(client) is None


def test_one_consumer_only_and_uncertain_outcome(client, monkeypatch):
    path = draft(client)
    assert decide(client, path).status_code == 200
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: take(client), range(4)))
    assert results.count(None) == 3
    with app.state.store.connect() as db:
        db.execute("UPDATE renames SET expires=0")
    assert client.get(path, headers=OP).json()["status"] == "unknown"
    assert take(client) is None
    assert decide(client, path).status_code == 409


def test_expired_previews_and_approvals(client):
    first = draft(client)
    second = draft(client)
    assert decide(client, second).status_code == 200
    with app.state.store.connect() as db:
        db.execute("UPDATE renames SET expires=0")
    assert take(client) is None
    for path in (first, second):
        assert client.get(path, headers=OP).json()["status"] == "expired"
        assert decide(client, path).status_code == 409


def conversation(client, monkeypatch):
    product = {"id": 1, "symbol": "B1", "name": "Balsam"}
    with monkeypatch.context() as patch:
        patch.setattr(orchestrator, "invoke", AsyncMock(return_value={"rows": [product]}))
        return client.post("/api/chat", json={"question": "B1"}, headers=OP).json()[
            "conversation_id"
        ]


@pytest.mark.parametrize("outcome", ["saved", "conflict", "rejected", "unknown", "expired"])
def test_chat_receipt_and_final_result(client, monkeypatch, outcome):
    cid = conversation(client, monkeypatch)
    history = "/api/conversations/" + cid
    path = draft(client)
    assert "renames" not in client.get(history, headers=OP).json()[0]
    decision = {"approve": True, "conversation_id": cid}
    accepted = client.post(path + "/decision", json=decision, headers=OP).json()
    assert accepted["conversation_id"] == cid
    assert client.post(path + "/decision", json=decision, headers=OP).status_code == 409

    def check(status):
        turn = client.get(history, headers=OP).json()[0]
        assert turn["renames"] == [
            {
                "id": accepted["id"],
                "status": status,
                "symbol": "B1",
                "old_name": "Balsam",
                "new_name": "Balsam 200 ml",
            }
        ]
        assert turn["evidence"][0]["data"]["rows"][0]["name"] == "Balsam"

    check("approved")
    if outcome != "expired":
        job = take(client)
        check("running")
    if outcome in ("expired", "unknown"):
        with app.state.store.connect() as db:
            db.execute("UPDATE renames SET expires=0")
    else:
        url = f"/api/sfera/{job['id']}/result"
        assert client.post(url, headers=WORKER, json={"status": outcome}).status_code == 200
    check(outcome)
    assert client.get(history, headers=DOCS).status_code == 404
    assert take(client) is None


def test_rename_link_requires_owned_chat_and_does_not_restore_it(client, monkeypatch):
    cid = conversation(client, monkeypatch)
    other = conversation(client, monkeypatch)
    path = draft(client)
    history = "/api/conversations/" + cid
    with app.state.store.connect() as db:
        db.execute("UPDATE turns SET owner='other' WHERE conversation=?", (other,))
    for chat_id in (other, "00000000-0000-0000-0000-000000000000"):
        decision = {"approve": True, "conversation_id": chat_id}
        assert client.post(path + "/decision", json=decision, headers=OP).status_code == 404
        assert take(client) is None
    decision = {"approve": True, "conversation_id": cid}
    assert client.post(path + "/decision", json=decision, headers=OP).status_code == 200
    job = take(client)
    assert client.delete(history, headers=OP).status_code == 204
    url = f"/api/sfera/{job['id']}/result"
    assert client.post(url, headers=WORKER, json={"status": "saved"}).status_code == 200
    assert client.get(history, headers=OP).status_code == 404
    assert client.get(path, headers=OP).json()["conversation_id"] is None
    assert client.get(path, headers=OP).json()["status"] == "saved"
    new = conversation(client, monkeypatch)
    assert "renames" not in client.get("/api/conversations/" + new, headers=OP).json()[0]
