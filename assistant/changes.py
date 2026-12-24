"""Jednorazowe zlecenia dla adaptera Sfery. Baza stanu jest niezależna od nexo."""

import os
import re
import secrets
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from assistant import orchestrator


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Target(Payload):
    server: str = Field(min_length=1, max_length=128)
    database: str = Field(min_length=1, max_length=128)


class Draft(Payload):
    product_id: int = Field(gt=0, le=2147483647)
    symbol: str = Field(min_length=1, max_length=64)
    old_name: str = Field(min_length=1, max_length=512)
    new_name: str = Field(min_length=1, max_length=255)

    @field_validator("new_name")
    @classmethod
    def validate_name(cls, value):
        if (
            value != value.strip()
            or not value.isprintable()
            or len(value.encode("utf-16-le")) > 510
        ):
            raise ValueError("Niedozwolona nazwa produktu.")
        return value


class Decision(Payload):
    approve: bool
    conversation_id: UUID | None = Field(default=None, strict=False)


class Receipt(Payload):
    status: Literal["saved", "conflict", "rejected", "unknown"]


def configure(app):
    app.state.target = None
    app.state.worker_token = None
    app.state.last_poll = None
    if os.getenv("SFERA_WRITES") != "1":
        return
    token = os.environ.get("SFERA_TOKEN", "").encode()
    if len(token) < 32 or token in app.state.tokens.values():
        raise RuntimeError("Ustaw oddzielny SFERA_TOKEN o długości co najmniej 32 znaków.")
    app.state.target = Target(
        server=os.environ.get("SFERA_SERVER", ""), database=os.environ.get("SFERA_DATABASE", "")
    )
    app.state.worker_token = token


def worker_access(state, credentials):
    token = credentials.credentials.encode() if credentials else b""
    if not state.worker_token or not secrets.compare_digest(state.worker_token, token):
        raise HTTPException(403, "Wymagany token adaptera.")


def operator_access(state, user):
    if user.role != "operator" or not state.target:
        raise HTTPException(403, "Operacje Sfery są niedostępne.")


def audit(db, job_id, status):
    db.execute(
        "INSERT INTO audit(role,conversation,event,tools) VALUES ('operator',?,?,'rename_product')",
        (job_id, status),
    )


def expire(db, now):
    rows = db.execute(
        """
        UPDATE renames SET status=CASE WHEN status='running' THEN 'unknown' ELSE 'expired' END
        WHERE status IN ('preview','approved','running') AND expires<=?
        RETURNING id,status
    """,
        (now,),
    ).fetchall()
    for row in rows:
        audit(db, row["id"], row["status"])


def public(row, state):
    job = {key: value for key, value in dict(row).items() if key not in {"owner", "version"}}
    job["adapter_seen"] = state.last_poll is not None and time.monotonic() - state.last_poll < 15
    return job


def expire_jobs(store):
    with store.connect() as db:
        expire(db, int(time.time()))


async def preview(state, user, draft):
    operator_access(state, user)
    if draft.new_name == draft.old_name:
        raise HTTPException(422, "Wpisz inną nazwę.")
    try:
        snapshot = await orchestrator.invoke("product_snapshot", {"product_id": draft.product_id})
    except orchestrator.ServiceError:
        raise HTTPException(502, "Nie udało się odczytać bieżącej wersji produktu.") from None
    rows = snapshot["rows"]
    if len(rows) != 1 or any(
        rows[0][k] != v for k, v in draft.model_dump(exclude={"new_name"}).items()
    ):
        raise HTTPException(409, "Produkt uległ zmianie. Wyszukaj go ponownie.")
    row = rows[0]
    if not re.fullmatch(r"[0-9A-F]{16}", row.get("version") or ""):
        raise HTTPException(502, "Brak prawidłowej wersji produktu w ERP.")
    if row["server"] != state.target.server or row["database"] != state.target.database:
        raise HTTPException(409, "Źródło odczytu ERP różni się od celu adaptera Sfery.")
    job = {
        **row,
        "id": str(uuid4()),
        "owner": user.owner,
        "new_name": draft.new_name,
        "status": "preview",
        "expires": int(time.time()) + 300,
    }
    with state.store.connect() as db:
        db.execute(
            """
            INSERT INTO renames(id,owner,server,[database],product_id,symbol,old_name,new_name,version,status,expires)
            VALUES (:id,:owner,:server,:database,:product_id,:symbol,:old_name,:new_name,:version,:status,:expires)
        """,
            job,
        )
        audit(db, job["id"], "preview")
    return public(job, state)


def inspect_job(state, user, job_id, decision=None):
    operator_access(state, user)
    now = int(time.time())
    with state.store.connect() as db:
        # Blokada zapisu przed odczytem stanu zapobiega podwójnemu zatwierdzeniu.
        db.execute("BEGIN IMMEDIATE")
        expire(db, now)
        row = db.execute(
            """
            SELECT * FROM renames WHERE id=? AND owner=? AND server=? AND [database]=?
        """,
            (job_id, user.owner, state.target.server, state.target.database),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Brak zlecenia.")
        if decision is not None:
            if row["status"] != "preview":
                raise HTTPException(409, "Podgląd wygasł lub decyzja już zapadła.")
            status = "approved" if decision.approve else "cancelled"
            if decision.approve and decision.conversation_id:
                # Zlecenie i jego powiązanie z rozmową muszą zostać zapisane razem.
                linked = db.execute(
                    """
                    INSERT INTO chat_renames(job_id, turn_id)
                    SELECT ?, id FROM turns WHERE owner=? AND conversation=?
                    ORDER BY id DESC LIMIT 1
                    """,
                    (job_id, user.owner, str(decision.conversation_id)),
                )
                if not linked.rowcount:
                    raise HTTPException(404, "Brak takiej rozmowy. Zlecenie nie zostało przyjęte.")
            row = db.execute(
                """
                UPDATE renames SET status=?, expires=? WHERE id=? RETURNING *
            """,
                (status, now + 60, job_id),
            ).fetchone()
            audit(db, job_id, status)
        link = db.execute(
            """SELECT t.conversation FROM chat_renames c JOIN turns t ON t.id=c.turn_id
               WHERE c.job_id=? AND t.owner=?""",
            (job_id, user.owner),
        ).fetchone()
    return {**public(row, state), "conversation_id": link[0] if link else None}


def claim(state, target):
    if target != state.target:
        raise HTTPException(409, "Nieprawidłowy cel operacji.")
    state.last_poll = time.monotonic()
    now = int(time.time())
    with state.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        expire(db, now)
        row = db.execute(
            """
            UPDATE renames SET status='running', expires=? WHERE id=(
                SELECT id FROM renames WHERE status='approved' AND server=? AND [database]=?
                ORDER BY expires, rowid LIMIT 1
            )
            RETURNING id,server,[database],product_id,symbol,old_name,new_name,version,expires
        """,
            (now + 180, target.server, target.database),
        ).fetchone()
        if row:
            audit(db, row["id"], "running")
            return dict(row)
    return None


def finish(state, job_id, result):
    with state.store.connect() as db:
        row = db.execute(
            """
            UPDATE renames SET status=? WHERE id=? AND status='running' AND server=? AND [database]=?
            RETURNING id
        """,
            (result.status, job_id, state.target.server, state.target.database),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Zlecenie nie jest w toku.")
        audit(db, job_id, result.status)
    return {"status": result.status}
