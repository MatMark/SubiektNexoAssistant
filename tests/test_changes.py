from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from assistant import orchestrator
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
