"""A disposable FTS5 projection. Content and permissions always come from business rows."""

import sqlite3
from typing import Any

import yaml

from server.core.terms import terms
from server.models.guidance import GuidanceRequest
from server.storage.codec import decode_json
from server.storage.events import digest, scope_of

# All SQL identifiers in the schema and projection come from this closed set.
_TABLES = {"skill": "skills", "cognition": "cognitions", "import": "imported_skills"}
_INDEX = """CREATE VIRTUAL TABLE IF NOT EXISTS rule_fts USING fts5(
    title, body, kind UNINDEXED, object_id UNINDEXED, scope UNINDEXED, tokenize='unicode61'
)"""


def available(db: sqlite3.Connection) -> bool:
    return bool(db.execute("SELECT 1 FROM pragma_module_list WHERE name = 'fts5'").fetchone())


def create_index(db: sqlite3.Connection) -> None:
    db.execute("CREATE TABLE search_state (ready INTEGER NOT NULL)")
    db.execute("INSERT INTO search_state VALUES(0)")
    db.execute(
        """CREATE TABLE search_catalog (
           seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, object_id TEXT NOT NULL,
           dirty INTEGER NOT NULL DEFAULT 1, UNIQUE(kind, object_id))"""
    )
    db.execute("CREATE INDEX pending_index ON search_catalog(dirty) WHERE dirty = 1")
    # Triggers only touch regular SQLite tables. Upgrading or writing without FTS5 stays safe.
    for kind, table in _TABLES.items():
        for action, alias in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            db.execute(
                f"""CREATE TRIGGER track_{table}_{action} AFTER {action} ON {table}
                    BEGIN
                      INSERT INTO search_catalog(kind,object_id) VALUES ('{kind}',{alias}.id)
                      ON CONFLICT(kind,object_id) DO UPDATE SET dirty=1;
                    END"""
            )
    if available(db):
        _refresh(db, full=True)


def _tokens(values: list[str]) -> str:
    return " ".join(word for text in values for word in terms(text))


def _upsert(db: sqlite3.Connection, entry: sqlite3.Row) -> None:
    seq, kind, key = entry["seq"], entry["kind"], entry["object_id"]
    table = _TABLES[kind]
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    db.execute("DELETE FROM rule_fts WHERE rowid=?", (seq,))
    if row:
        if kind == "cognition":
            title, body = "", [row["content"]]
        else:
            title = row["name"]
            body = [*decode_json(row["procedure"]), *decode_json(row["constraints"])]
        scope = digest([row["agent_id"], row["domain"], row["intent"]])
        db.execute(
            "INSERT INTO rule_fts(rowid,title,body,kind,object_id,scope) VALUES (?,?,?,?,?,?)",
            (seq, _tokens([title]), _tokens(body), kind, key, scope),
        )
    db.execute("UPDATE search_catalog SET dirty=0 WHERE seq=?", (seq,))


def _refresh(db: sqlite3.Connection, *, full: bool) -> None:
    db.execute("SAVEPOINT refresh_search")
    try:
        if full:
            db.execute(_INDEX)
            db.execute("DELETE FROM rule_fts")
            db.execute("UPDATE search_catalog SET dirty=1")
            for kind, table in _TABLES.items():
                db.execute(
                    "INSERT OR IGNORE INTO search_catalog(kind,object_id) "
                    f"SELECT ?,id FROM {table}",
                    (kind,),
                )
        while pending := db.execute(
            "SELECT * FROM search_catalog WHERE dirty=1 LIMIT 256"
        ).fetchall():
            for entry in pending:
                _upsert(db, entry)
        if full:
            db.execute("UPDATE search_state SET ready=1")
    except (sqlite3.Error, TypeError, ValueError, KeyError, yaml.YAMLError):
        # Preserve the dirty markers. No partly refreshed index can be queried.
        db.execute("ROLLBACK TO refresh_search")
        db.execute("UPDATE search_state SET ready=0")
    finally:
        db.execute("RELEASE refresh_search")


def synchronize(db: sqlite3.Connection) -> None:
    if not db.execute("SELECT 1 FROM search_catalog WHERE dirty=1 LIMIT 1").fetchone():
        return
    if not available(db):
        db.execute("UPDATE search_state SET ready=0")
    elif ready(db, check_pending=False):
        _refresh(db, full=False)


def ready(db: sqlite3.Connection, *, check_pending: bool = True) -> bool:
    if not db.execute("SELECT ready FROM search_state").fetchone()[0]:
        return False
    return (
        not check_pending
        or not db.execute("SELECT 1 FROM search_catalog WHERE dirty=1 LIMIT 1").fetchone()
    )


def rebuild(db: sqlite3.Connection) -> dict[str, Any]:
    if not available(db):
        return {"ready": False, "indexed": 0, "reason": "fts_unavailable"}
    _refresh(db, full=True)
    if not ready(db):
        return {"ready": False, "indexed": 0, "reason": "rebuild_failed"}
    count = db.execute("SELECT COUNT(*) FROM rule_fts").fetchone()[0]
    return {"ready": True, "indexed": count}


def search(db: sqlite3.Connection, request: GuidanceRequest, query: str) -> sqlite3.Cursor:
    # Only return IDs for the requested scope. Fetch current details in ranked batches.
    return db.execute(
        """SELECT f.kind, f.object_id, bm25(rule_fts,4.0,1.0) AS relevance,
                  CASE WHEN f.kind='skill' THEN 0 ELSE 1 END AS tier
           FROM rule_fts f
           LEFT JOIN skills s ON f.kind='skill' AND s.id=f.object_id
           LEFT JOIN cognitions c ON f.kind='cognition' AND c.id=f.object_id
           LEFT JOIN imported_skills i ON f.kind='import' AND i.id=f.object_id
           WHERE rule_fts MATCH ? AND f.scope=? AND (?=0 OR f.kind='skill')
           AND (s.status='verified' OR i.status='candidate'
                OR (c.status='candidate' AND c.superseded_by IS NULL AND c.risk_level!='high'
                    AND NOT EXISTS (SELECT 1 FROM skill_sources rel
                                    WHERE rel.cognition_id=c.id)))
           ORDER BY tier, relevance, s.exam_score DESC,
             CASE COALESCE(c.weight,i.weight)
                WHEN 'high' THEN 2 WHEN 'medium' THEN 1 ELSE 0 END DESC,
             COALESCE(c.confidence,i.confidence) DESC,
             COALESCE(s.updated_at,c.updated_at,i.updated_at) DESC, f.object_id""",
        (query, digest(scope_of(request)), int(request.risk_level == "high")),
    )
