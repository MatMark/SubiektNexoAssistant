"""Wyszukiwanie hybrydowe w dokumentacji lokalnej."""

import asyncio
from typing import Annotated, Any

import psycopg
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from psycopg.rows import dict_row
from pydantic import Field
from starlette.responses import JSONResponse

from assistant.documents import words
from assistant.embeddings import embed

server = FastMCP(
    "Subiekt Knowledge",
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=["knowledge:8000", "127.0.0.1:8000", "127.0.0.1:18081"]
    ),
)

STOP = {
    "jest",
    "jestes",
    "jakie",
    "jaki",
    "jaka",
    "jak",
    "ktore",
    "ktora",
    "ktory",
    "gdzie",
    "czego",
    "ile",
    "czy",
    "musi",
    "mozna",
    "sie",
    "dla",
    "nie",
    "lub",
    "oraz",
    "byc",
    "ktorej",
    "ktorym",
    "oznacza",
    "moge",
    "podaje",
}


def lexical_query(question: str) -> list[str]:
    terms = [
        t
        for t in words(question)
        if len(t) >= 3
        and t not in STOP
        and not t.startswith(("kolumn", "tabel"))
        and t not in {"pole", "polu", "pola"}
    ]
    if not terms:
        raise ValueError("Podaj bardziej szczegółowe pytanie o dokumentację.")
    return list(dict.fromkeys(t[:6] + ":*" if len(t) >= 4 else t for t in terms))[:24]


# Reciprocal rank fusion. Kandydaci z obu list pozostają w rankingu.
SEARCH = """
WITH semantic AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(vector)s::vector, id) AS pos
    FROM chunks ORDER BY embedding <=> %(vector)s::vector, id LIMIT 40
), hits AS (
    SELECT id, count(*) OVER (PARTITION BY term) AS frequency
    FROM unnest(%(terms)s::text[]) term
    JOIN chunks ON tokens @@ to_tsquery('simple', term)
), weights AS (
    SELECT id, sum(ln(1.0 + (SELECT count(*) FROM chunks) / frequency::float)) AS weight
    FROM hits GROUP BY id
), lexical AS (
    SELECT id, row_number() OVER (ORDER BY weight DESC, id) AS pos
    FROM weights ORDER BY weight DESC, id LIMIT 40
), fusion AS (
    SELECT id, coalesce(1.0 / (10 + semantic.pos), 0)
             + coalesce(1.0 / (10 + lexical.pos), 0) AS score
    FROM semantic FULL JOIN lexical USING (id)
)
SELECT c.document, c.source, c.body AS passage
FROM fusion JOIN chunks c USING (id)
ORDER BY score DESC, c.id LIMIT %(limit)s
"""


def search(question: str, limit: int):
    terms = lexical_query(question)
    vector = embed([question], query=True)[0]
    with psycopg.connect(
        host="db", dbname="nexo", user="knowledge_reader", connect_timeout=5, row_factory=dict_row
    ) as db:
        db.read_only = True
        return db.execute(SEARCH, {"vector": vector, "terms": terms, "limit": limit}).fetchall()


@server.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"service": "knowledge"})


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def search_docs(
    question: Annotated[str, Field(min_length=3, max_length=500)],
    limit: Annotated[int, Field(ge=1, le=10)] = 5,
) -> dict[str, Any]:
    """Wyszukaj w dokumentacji nexo i instrukcjach fragmenty z nazwami źródeł do cytowania."""
    try:
        results = await asyncio.to_thread(search, question, limit)
    except psycopg.Error:
        raise RuntimeError("Indeks niedostępny. Sprawdź PostgreSQL i uruchom importer.") from None
    return {"results": results}


if __name__ == "__main__":
    server.run(transport="streamable-http")
