"""Jednorazowy importer uruchamiany osobno od serwera MCP."""

import os
from pathlib import Path

import psycopg
from psycopg import sql

from assistant.documents import documents, words
from assistant.embeddings import embed


def rebuild(root: Path):
    password = os.environ["KNOWLEDGE_PASSWORD"]
    if not password or password == os.environ.get("PGPASSWORD"):
        raise ValueError("Ustaw dwa różne hasła do PostgreSQL.")
    docs = sorted(documents(root), key=lambda item: len(item.body))
    if not docs:
        raise ValueError("Brak dokumentów do indeksacji. Poprzedni indeks pozostaje bez zmian.")
    print(f"Dokumenty: {len({d.source for d in docs})}, fragmenty: {len(docs)}")
    with psycopg.connect(host="db", dbname="nexo", user="postgres") as db:
        db.execute("SELECT pg_advisory_xact_lock(752314)")
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='knowledge_reader'").fetchone():
            db.execute("CREATE ROLE knowledge_reader LOGIN")
        db.execute(sql.SQL("ALTER ROLE knowledge_reader PASSWORD {}").format(sql.Literal(password)))
        db.execute("""
            CREATE TABLE IF NOT EXISTS chunks (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                document text NOT NULL, source text NOT NULL, body text NOT NULL,
                tokens tsvector NOT NULL, embedding vector(384) NOT NULL
            )
        """)
        db.execute("GRANT SELECT ON chunks TO knowledge_reader")
        db.execute("CREATE INDEX IF NOT EXISTS chunks_tokens ON chunks USING gin(tokens)")
        db.execute("DELETE FROM chunks")
        batch_size = 12
        with db.cursor() as cur:
            for i in range(0, len(docs), batch_size):
                batch = docs[i : i + batch_size]
                vectors = embed([d.body for d in batch])
                cur.executemany(
                    """
                    INSERT INTO chunks(document, source, body, tokens, embedding)
                    VALUES (%s, %s, %s, to_tsvector('simple', %s), %s::vector)
                """,
                    [
                        (d.document, d.source, d.body, " ".join(words(d.body)), v)
                        for d, v in zip(batch, vectors, strict=True)
                    ],
                )
                if i % 240 == 0:
                    print(f"Zapisano {i + len(batch)}/{len(docs)}")
        db.execute("ANALYZE chunks")
    print("Indeks gotowy.")


if __name__ == "__main__":
    rebuild(Path("/docs"))
