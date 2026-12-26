"""Track immutable, scoped dependencies of offline artifacts. No model bytes are stored."""

import sqlite3

from server.core.errors import ConflictError
from server.models.confirmation import Artifact
from server.models.standard import Scope
from server.storage.confirmations import approved
from server.storage.events import digest


def _manifest(scope: Scope, item: Artifact) -> dict[str, str]:
    labels = {dep.label.cognition_id: dep.label.model_dump(mode="json")
              for dep in item.dependencies}
    # Current permissions may change. Bind the original shortlist, source and approval only.
    stamp = digest(["source-dependencies-v1", scope.key, item.revision, labels])
    return dict.fromkeys(labels, stamp)


def _bound(db: sqlite3.Connection, scope: Scope, revision: str) -> dict[str, str]:
    return {r["cognition_id"]: r["manifest"] for r in db.execute(
        """SELECT cognition_id,manifest FROM artifact_sources
           WHERE agent_id=? AND domain=? AND intent=? AND artifact=?""",
        (*scope.key, revision),
    )}


def _eligible(db: sqlite3.Connection, scope: Scope, item: Artifact) -> bool:
    for dep in item.dependencies:
        if (dep.receipt.scope != scope or dep.label.fingerprint != dep.receipt.fingerprint
                or dep.label not in approved(db, scope, dep.receipt, set(dep.authorized))):
            return False
    return True


def register(db: sqlite3.Connection, scope: Scope, item: Artifact) -> str:
    manifest = _manifest(scope, item)
    old = _bound(db, scope, item.revision)
    if (old and old != manifest) or not _eligible(db, scope, item):
        raise ConflictError("Training sources changed, lost permission or lack current review.")
    if not old:
        db.executemany(
            """INSERT INTO artifact_sources
               (agent_id,domain,intent,artifact,cognition_id,manifest) VALUES (?,?,?,?,?,?)""",
            [(*scope.key, item.revision, key, stamp) for key, stamp in manifest.items()],
        )
    return item.revision


def current(db: sqlite3.Connection, scope: Scope, item: Artifact) -> bool:
    return (_bound(db, scope, item.revision) == _manifest(scope, item)
            and _eligible(db, scope, item))


def affected(db: sqlite3.Connection, scope: Scope, cognition_id: str) -> tuple[str, ...]:
    return tuple(r["artifact"] for r in db.execute(
        """SELECT artifact FROM artifact_sources
           WHERE agent_id=? AND domain=? AND intent=? AND cognition_id=? ORDER BY artifact""",
        (*scope.key, cognition_id),
    ))
