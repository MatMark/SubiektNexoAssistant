"""Punkt wejścia FastAPI. Tylko API ma dostęp do obu sieci MCP."""

import asyncio
import hashlib
import logging
import os
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from assistant import changes, orchestrator
from assistant.state import Store

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Actor:
    role: str
    owner: str


@asynccontextmanager
async def startup(app):
    operator = os.getenv("API_TOKEN", "")
    docs = os.getenv("DOCS_TOKEN", "")
    if len(operator) < 32 or len(docs) < 32 or docs == operator:
        raise RuntimeError("Wymagane są dwa różne tokeny o długości co najmniej 32 znaków.")
    app.state.tokens = {"operator": operator.encode(), "docs": docs.encode()}
    changes.configure(app)
    app.state.store = Store(os.getenv("STATE_DB", "local/chat.sqlite"))
    yield


app = FastAPI(title="Subiekt Nexo Assistant", lifespan=startup, openapi_url=None)


def authenticate(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    token = credentials.credentials.encode() if credentials else b""
    for role, expected in request.app.state.tokens.items():
        if secrets.compare_digest(expected, token):
            return Actor(role, hashlib.sha256(token).hexdigest())
    raise HTTPException(401, "Wymagany poprawny token.", headers={"WWW-Authenticate": "Bearer"})


User = Annotated[Actor, Depends(authenticate)]


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=1500)
    source: Literal["auto", "erp", "knowledge"] = "auto"
    conversation_id: UUID | None = None


@app.get("/health")
def health():
    return {"service": "api"}


@app.get("/api/me")
def me(request: Request, user: User):
    return {
        "role": user.role,
        "can_rename": user.role == "operator" and bool(request.app.state.target),
    }


@app.post("/api/renames")
async def rename_preview(request: Request, user: User, draft: changes.Draft):
    return await changes.preview(request.app.state, user, draft)


@app.get("/api/renames/{job_id}")
def rename_status(job_id: UUID, request: Request, user: User):
    return changes.inspect_job(request.app.state, user, str(job_id))


@app.post("/api/renames/{job_id}/decision")
def rename_decision(job_id: UUID, request: Request, user: User, decision: changes.Decision):
    return changes.inspect_job(request.app.state, user, str(job_id), decision)


def require_worker(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    changes.worker_access(request.app.state, credentials)


@app.post("/api/sfera/claim", dependencies=[Depends(require_worker)])
def claim(request: Request, target: changes.Target):
    return changes.claim(request.app.state, target)


@app.post("/api/sfera/{job_id}/result", dependencies=[Depends(require_worker)])
def finish(job_id: UUID, request: Request, result: changes.Receipt):
    return changes.finish(request.app.state, str(job_id), result)


@app.get("/api/conversations")
def conversations(request: Request, user: User):
    return request.app.state.store.conversations(user.owner)


@app.get("/api/conversations/{conversation_id}")
def history(conversation_id: UUID, request: Request, user: User):
    store = request.app.state.store
    if user.role == "operator":
        changes.expire_jobs(store)
    turns = store.history(user.owner, str(conversation_id), include_changes=user.role == "operator")
    if not turns:
        raise HTTPException(404, "Brak takiej rozmowy.")
    return turns


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: UUID, request: Request, user: User):
    if not request.app.state.store.delete_conversation(user, str(conversation_id)):
        raise HTTPException(404, "Brak takiej rozmowy.")
    return Response(status_code=204)


@app.get("/api/audit")
def audit(request: Request, user: User):
    if user.role != "operator":
        raise HTTPException(403, "Brak dostępu do audytu.")
    store = request.app.state.store
    changes.expire_jobs(store)
    return store.audit()


@app.post("/api/chat")
async def chat(payload: Question, request: Request, user: User):
    store = request.app.state.store
    if user.role != "operator" and payload.source == "erp":
        raise HTTPException(403, "Ten token umożliwia dostęp tylko do dokumentacji.")
    conversation = str(payload.conversation_id or uuid4())
    previous = store.history(user.owner, conversation, limit=3) if payload.conversation_id else []
    if payload.conversation_id and not previous:
        raise HTTPException(404, "Brak takiej rozmowy.")
    tools = []
    try:
        async with asyncio.timeout(360):
            result = await orchestrator.answer(
                payload.question,
                previous,
                user.role,
                tools,
                payload.source,
                can_rename=user.role == "operator" and bool(request.app.state.target),
            )
    except Exception as error:  # noqa: BLE001 - wspólna granica audytu, bez szczegółów SDK w HTTP
        store.record(user, conversation, "failed", tools)
        logger.warning("Błąd rozmowy %s (%s)", conversation, type(error).__name__)
        detail = str(error) if isinstance(error, orchestrator.ServiceError) else "Błąd asystenta."
        raise HTTPException(502, detail) from None
    if not store.record(
        user,
        conversation,
        "answered",
        tools,
        payload.question,
        result,
        followup=payload.conversation_id is not None,
    ):
        raise HTTPException(404, "Brak takiej rozmowy.")
    return {"conversation_id": conversation, **result}


frontend = Path(__file__).resolve().parents[1] / "frontend/dist"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
