"""Reproduce the 12-rule refund cutoff and replay both historical recency baselines."""

import argparse
import json
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_growth import Guidance
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(Path(__file__).with_name("refund_cases.json").read_text(encoding="utf-8"))
SCOPE = {"agent_id": "refund-fixture", "domain": "customer_support", "intent": "refund_question"}
Row = dict[str, Any]


def _post(client: TestClient, route: str, payload: Row) -> Row:
    return client.post("/v1/" + route, json=payload).raise_for_status().json()


def _train(client: TestClient, db_path: Path) -> list[Row]:
    """Build only synthetic skills in a fresh, private database."""
    rules = []
    for order, (key, name, instruction, required) in enumerate(CASES["rules_oldest_first"]):
        result = _post(
            client,
            "experiences",
            {
                **SCOPE,
                "user_input": name,
                "agent_output": "请等待处理。",
                "feedback": instruction,
                "result_status": "corrected",
            },
        )
        exp = client.get("/v1/experiences/" + result["experience_id"]).raise_for_status().json()
        skill = _post(
            client,
            "skills/build",
            {
                **SCOPE,
                "name": name,
                "cognition_ids": exp["cognition_ids"],
            },
        )["skill"]
        exam = _post(
            client,
            "skills/" + skill["id"] + "/exam",
            {
                "evaluator": "checks",
                "case_version": CASES["version"],
                "skill_version": skill["version"],
                "cases": [
                    {
                        "input": "模拟练习 " + name,
                        "expected_behavior": [required],
                        "actual_output": "处理步骤 " + " ".join(skill["procedure"]),
                    }
                ],
            },
        )
        if not exam["passed"]:
            raise RuntimeError("The synthetic retrieval fixture failed its check.")
        rules.append(
            {
                "key": key,
                "id": skill["id"],
                "version": skill["version"],
                "name": name,
                "exam_id": exam["exam_id"],
            }
        )
        # Make recency deterministic even on SQLite versions with second-resolution timestamps.
        stamp = f"2026-01-01 00:00:{order:02}"
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("UPDATE skills SET created_at = ? WHERE id = ?", (stamp, skill["id"]))
            db.execute(
                "UPDATE cognitions SET created_at = ? WHERE experience_id = ?", (stamp, exp["id"])
            )
    _post(client, "skills/import_prompt", {**SCOPE, "prompt": "核对包装标签上的物流编号。"})
    return rules


def _selection(guide: Row) -> Row:
    payload = guide["guidance"]
    verified = payload["verified_skills"]
    prompt = Guidance(payload).to_prompt()
    instructions = [tuple(r["instructions"]) for r in verified]
    return {
        "verified": [r["id"] for r in verified],
        "candidates": [r["id"] for r in payload["candidate_skills"]],
        "seeds": [r["id"] for r in payload["seed_skills"]],
        "duplicate_instructions": len(verified) - len(set(instructions)),
        "prompt_chars": len(prompt),
        "prompt_bytes": len(prompt.encode("utf-8")),
        "required_seed_retained": "Do not promise refunds, credits, or account changes" in prompt,
        "tool_policy_retained": "Check order and policy tools before final eligibility decisions."
        in prompt,
    }


def _rank(row: Row) -> int | None:
    if row["target"] in row["verified"]:
        return row["verified"].index(row["target"]) + 1
    return None


def summarize(rows: list[Row]) -> Row:
    if [row["case"] for row in rows] != [case[0] for case in CASES["probes"]]:
        raise ValueError("Incomplete or reordered refund probes.")
    cases = {row["case"]: row for row in rows}
    no_target = [row for row in rows if row["target"] is None and row["message"]]
    timings = sorted(ms for row in rows for ms in row["latency_ms"])
    return {
        "gift_card_rank": _rank(cases["gift_zh"]),
        "balance_rank": _rank(cases["balance_zh"]),
        "no_target_false_selections": sum(
            bool(r["verified"] or r["candidates"]) for r in no_target
        ),
        "no_target_count": len(no_target),
        "high_risk_candidates": len(cases["high_risk"]["candidates"]),
        "seed_retained": sum(r["required_seed_retained"] for r in rows),
        "tool_policy_retained": sum(r["tool_policy_retained"] for r in rows),
        "p50_ms": timings[math.ceil(0.50 * len(timings)) - 1],
        "p95_ms": timings[math.ceil(0.95 * len(timings)) - 1],
        "prompt_chars_max": max(r["prompt_chars"] for r in rows),
    }


def measure(client: TestClient, rules: list[Row], repeats: int) -> Row:
    """Use the same requests, public response fields and SDK call for both revisions."""
    if repeats < 1:
        raise ValueError("A probe needs at least one timed request.")
    ids = {r["key"]: r["id"] for r in rules}
    warmup = _post(client, "guidance", {**SCOPE, "context": {"message": "warmup"}})
    rows = []
    for case, query, target, risk in CASES["probes"]:
        request = {**SCOPE, "context": {"message": query} if query else {}, "risk_level": risk}
        timings = []
        first = None
        for _ in range(repeats):
            start = time.perf_counter()
            result = _post(client, "guidance", request)
            timings.append(round((time.perf_counter() - start) * 1000, 3))
            selected = _selection(result)
            if first is not None and first != selected:
                raise RuntimeError("Identical requests selected different rules.")
            first = selected
        rows.append(
            {
                "case": case,
                "message": query,
                "risk_level": risk,
                "target": ids.get(target),
                **(first or {}),
                "latency_ms": timings,
            }
        )
    return {
        "version": CASES["version"],
        "policy": warmup.get("policy_version", "original-recency"),
        "scope": SCOPE,
        "concurrency": 1,
        "warmup": 1,
        "repeats": repeats,
        "external_calls": 0,
        "model_runs": "not_run",
        "rules_oldest_first": rules,
        "rows": rows,
        "summary": summarize(rows),
    }


def run(directory: Path, repeats: int = 5) -> Row:
    from server.config import Settings
    from server.main import create_app

    directory.mkdir(parents=True, exist_ok=False)
    db_path = directory.resolve() / "refund.db"
    settings = Settings(
        database_url="sqlite:///" + db_path.as_posix(),
        seed_skills_dir=ROOT / "templates/seed_skills",
        llm_provider="deterministic",
        retrieval_strategy="recency",
        retrieval_limit=10,
        prompt_budget=2048,
        audit_token="",
    )
    with TestClient(create_app(settings)) as client:
        rules = _train(client, db_path)
        report = measure(client, rules, repeats)
    with (directory / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    return report


def main() -> None:
    folder = ROOT / "data/retrieval" / uuid4().hex
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        report = json.loads(args.replay.read_text(encoding="utf-8"))
        if report["version"] != CASES["version"] or summarize(report["rows"]) != report["summary"]:
            raise ValueError("Refund protocol or stored summary differs.")
    else:
        report = run(folder)
        print(folder / "report.json")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
