"""Group reviewed-workflow feedback without turning frequency into authority."""

import sqlite3
from collections import defaultdict

from server.core.errors import ConflictError
from server.models.standard import Change, ChangeSet, Example, Proposal
from server.storage.sources import eligible_sources
from server.storage.standard_proof import read_example


def collect(db: sqlite3.Connection, active: Proposal) -> ChangeSet:
    scope, revision = active.scope, active.revision
    # The substring narrows the scan. Every candidate must also pass a scoped reconstruction
    # including the full request digest and the recipient's original recommendation.
    ids = [r["id"] for r in db.execute(
        """SELECT c.id FROM cognitions c JOIN experiences x ON x.id=c.experience_id
           WHERE c.agent_id=? AND c.domain=? AND c.intent=?
           AND instr(x.metadata, 'agl_standard')>0 AND instr(x.metadata, ?)>0
           ORDER BY c.rowid""", (*scope.key, revision),
    )]
    rows = eligible_sources(db, ids, scope.key)
    withdrawn = {r[0] for r in db.execute(
        """SELECT evidence FROM standard_withdrawals
           WHERE agent_id=? AND domain=? AND intent=?""", scope.key,
    )}
    groups: dict[tuple[str, str], list[Example]] = defaultdict(list)
    for key in ids:
        if key not in rows:
            continue
        item = read_example(db, scope, key, rows[key])
        if item.evidence in withdrawn or not item.origin or item.origin.revision != revision:
            continue
        if item.field != active.field or item.observed != active.action(item.value):
            raise ConflictError("Feedback does not describe the active recommendation.")
        groups[item.value, item.correction].append(item)
    changes = []
    for (value, proposed), items in sorted(groups.items()):
        unique: dict[str, str] = {}
        for item in items:
            if item.origin:
                unique.setdefault(item.origin.run_id, item.cognition_id)
        changes.append(Change(
            value=value, current=items[0].observed, proposed=proposed,
            roles=tuple(sorted({i.origin.role for i in items if i.origin})),
            workers=len({i.contributor for i in items}), submissions=len(items),
            sources=tuple(unique.values()),
        ))
    return ChangeSet(revision=revision, field=active.field, changes=tuple(changes))


def successor(active: Proposal, report: ChangeSet) -> list[str]:
    if not report.changes or report.revision != active.revision or report.conflicted:
        raise ConflictError("Resolve conflicting, missing or outdated feedback before drafting.")
    changed = {item.value for item in report.changes}
    kept = [item.cognition_id for item in active.examples if item.value not in changed]
    return [*kept, *(key for change in report.changes for key in change.sources)]


def check_feedback(db: sqlite3.Connection, prior: Proposal, draft: Proposal) -> None:
    if prior.require_role_exams and not draft.require_role_exams:
        raise ConflictError("Feedback on a role-tested standard requires a per-role exam.")
    linked = [item for item in draft.examples if item.origin and item not in prior.examples]
    if not linked:
        return
    if any(item.origin and item.origin.revision != prior.revision for item in linked):
        raise ConflictError("Reconfirm corrections against the current publication.")
    expected = successor(prior, collect(db, prior))
    if (draft.roles != prior.roles
            or set(expected) != {item.cognition_id for item in draft.examples}):
        raise ConflictError("Feedback, scope or unaffected sources changed since review.")
