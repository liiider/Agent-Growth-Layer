"""Check the actual SQLite write and guidance records before issuing a score."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from benchmark.protocol import Record, check


def _training(db: sqlite3.Connection, case: Record, snap: Record, risk: str) -> None:
    key = case["id"]
    experience = db.execute(
        """SELECT agent_id, intent, domain, risk_level, user_input, agent_output, feedback,
                  result_status, extraction_status, event_id FROM experiences WHERE id = ?""",
        (snap["experience_id"],),
    ).fetchone()
    check(experience == (key, key, case["domain"], risk, case["initial"],
                         case["actions"][case["default"]], case["correction"],
                         "corrected", "succeeded", key + ".feedback"), "Experience mismatch")
    candidate = db.execute(
        """SELECT experience_id, agent_id, intent, domain, status FROM cognitions WHERE id = ?""",
        (snap["candidate_id"],),
    ).fetchone()
    check(candidate == (snap["experience_id"], key, key, case["domain"], "candidate"),
          "Unlinked candidate")


def _guidance(db: sqlite3.Connection, case: Record, row: Record, fixed: Record) -> None:
    key = case["id"]
    task = f"{key}.{row['index']}"
    snap = row["snapshot"]
    for phase, field in (("seed", "seed_id"), ("learned", "guidance_id")):
        records = db.execute(
            """SELECT agent_id, intent, domain, risk_level, task_id, run_id, diagnostics
               FROM guidance_requests WHERE id = ?""", (snap[field],),
        ).fetchone()
        check(records is not None and records[:6] == (
            key, key, case["domain"], fixed["risk"], task, task + "." + phase,
        ), "Wrong guidance scope")
        diag = json.loads(records[6])
        check(diag["strategy"] == fixed["retrieval_strategy"]
              and diag["limit"] == fixed["retrieval_limit"]
              and diag["budget"] == fixed["prompt_budget"]
              and not diag["fallback"], "Unexpected retrieval settings")
        extra = db.execute(
            """SELECT layer, id FROM guidance_rules
               WHERE guidance_id = ? AND layer != 'seed'""", (snap[field],),
        ).fetchall()
        hit = phase == "learned" and snap["candidate_returned"]
        check(extra == ([("candidate", snap["candidate_id"])] if hit else []),
              "Wrong guidance evidence")


def audit_database(path: Path, cases: list[Record], trace: list[Record], fixed: Record) -> None:
    """Keep local SQL evidence private. Never load the production or training database."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        sizes = db.execute(
            """SELECT (SELECT count(*) FROM experiences), (SELECT count(*) FROM cognitions),
                      (SELECT count(*) FROM guidance_requests), (SELECT count(*) FROM feedback)"""
        ).fetchone()
        n = len(cases)
        check(sizes == (n, n, 8 * n, 0) and len(trace) == n * 4, "Unexpected write count")
        for i, case in enumerate(cases):
            _training(db, case, trace[4 * i]["snapshot"], fixed["risk"])
            for row in trace[4 * i:4 * (i + 1)]:
                _guidance(db, case, row, fixed)
