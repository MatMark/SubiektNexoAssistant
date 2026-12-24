"""Historia widoczna dla właściciela tokenu i osobny dziennik zdarzeń."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY, owner TEXT NOT NULL, conversation TEXT NOT NULL,
                    created TEXT DEFAULT CURRENT_TIMESTAMP, question TEXT NOT NULL,
                    answer TEXT NOT NULL, evidence TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_owner ON turns(owner, conversation, id);
                CREATE TABLE IF NOT EXISTS audit(
                    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                    role TEXT NOT NULL, conversation TEXT NOT NULL, event TEXT NOT NULL,
                    tools TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS renames(
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, server TEXT NOT NULL,
                    [database] TEXT NOT NULL, product_id INTEGER NOT NULL, symbol TEXT NOT NULL,
                    old_name TEXT NOT NULL, new_name TEXT NOT NULL, version TEXT NOT NULL,
                    expires INTEGER NOT NULL, status TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_status ON renames(status, expires);
            """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def conversations(self, owner):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    """
                SELECT t.conversation AS id, substr(t.question,1,100) AS title, g.updated
                FROM turns t JOIN (
                    SELECT min(id) first_id, max(id) last_id, max(created) updated
                    FROM turns WHERE owner=? GROUP BY conversation
                ) g ON t.id=g.first_id ORDER BY g.last_id DESC LIMIT 100
            """,
                    (owner,),
                )
            ]

    def history(self, owner, conversation, limit=100):
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT question, answer, evidence, created FROM turns
                WHERE owner=? AND conversation=? ORDER BY id DESC LIMIT ?
            """,
                (owner, conversation, limit),
            ).fetchall()
            return [{**r, "evidence": json.loads(r["evidence"])} for r in reversed(rows)]

    def delete_conversation(self, actor, conversation):
        with self.connect() as db:
            deleted = db.execute(
                "DELETE FROM turns WHERE owner=? AND conversation=?",
                (actor.owner, conversation),
            )
            if not deleted.rowcount:
                return False
            db.execute(
                "INSERT INTO audit(role,conversation,event,tools) VALUES (?,?,'deleted','')",
                (actor.role, conversation),
            )
            return True

    def record(
        self, actor, conversation, event, tools, question=None, result=None, *, followup=False
    ):
        with self.connect() as db:
            if followup:
                # Odpowiedź modelu mogła nadejść po usunięciu rozmowy w innej karcie.
                db.execute("BEGIN IMMEDIATE")
                if not db.execute(
                    "SELECT 1 FROM turns WHERE owner=? AND conversation=? LIMIT 1",
                    (actor.owner, conversation),
                ).fetchone():
                    return False
            if result is not None:
                db.execute(
                    """
                    INSERT INTO turns(owner,conversation,question,answer,evidence)
                    VALUES (?,?,?,?,?)
                """,
                    (
                        actor.owner,
                        conversation,
                        question,
                        result["answer"],
                        json.dumps(result["evidence"], ensure_ascii=False),
                    ),
                )
            db.execute(
                """
                INSERT INTO audit(role,conversation,event,tools) VALUES (?,?,?,?)
            """,
                (actor.role, conversation, event, ",".join(tools)),
            )
            return True

    def audit(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 100")]
