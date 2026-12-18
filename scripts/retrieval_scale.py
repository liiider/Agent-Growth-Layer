"""Synthetic, pre-registered scope/latency probes for the installed AGL HTTP path."""

import argparse
import json
import math
import random
import sqlite3
import time
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from agent_growth import Guidance
from fastapi.testclient import TestClient

from scripts.retrieval_baseline import ROOT, SCOPE, _train, measure
from server.config import Settings
from server.main import create_app
from server.storage.audit import AuditRepository
from server.storage.events import digest
from server.storage.sqlite import connect, initialize_database, rebuild_index

Row = dict[str, Any]
Strategy = Literal["recency", "bm25"]
STRATEGIES: tuple[Strategy, ...] = ("recency", "bm25")
WARMUP = 3
LABELS = [
    ("礼品卡", "gift card"),
    ("账户余额", "account balance"),
    ("运费", "delivery charge"),
    ("优惠券", "coupon"),
    ("订阅", "subscription"),
    ("预售", "preorder"),
    ("积分", "points"),
    ("跨境", "cross border"),
    ("发票", "invoice"),
    ("会员", "membership"),
]


def _config(path: Path, strategy: Strategy) -> Settings:
    return Settings(
        database_url="sqlite:///" + path.resolve().as_posix(),
        retrieval_strategy=strategy,
        retrieval_limit=10,
        prompt_budget=2048,
        seed_skills_dir=ROOT / "templates" / "seed_skills",
        llm_provider="deterministic",
        audit_token="",
    )


def _fixtures(db: sqlite3.Connection, size: int) -> list[Row]:
    """Bulk load test-only verified rows in a new, never reused fixture DB."""
    ids = random.Random(17).sample(range(size), len(LABELS))
    probes: list[Row] = []
    for idx in range(size):
        zh, en = LABELS[ids.index(idx) if idx in ids else idx % len(LABELS)]
        key = f"policy{idx:05d}"
        exp, cog, skill = f"exp_{idx}", f"cog_{idx}", f"skill_{idx}"
        title = f"{key} {zh} {en}"
        instruction = f"{key} 核对{zh}凭据。Confirm {en} receipt."
        text = json.dumps([instruction], ensure_ascii=False)
        refs = json.dumps([cog])
        scope = (SCOPE["agent_id"], SCOPE["domain"], SCOPE["intent"])
        db.execute(
            """INSERT INTO experiences
            (id,agent_id,domain,intent,user_input,agent_output,tools_used,retrieved_context,
             result_status,risk_level,extraction_status,metadata)
            VALUES(?,?,?,?,?,?,'[]','[]','corrected','low','succeeded','{}')""",
            (exp, *scope, title, instruction),
        )
        db.execute(
            """INSERT INTO cognitions
            (id,experience_id,type,content,agent_id,domain,intent,confidence,risk_level,
             weight,status,evidence_refs)
            VALUES(?,?,'rule',?,?,?,?,0.8,'low','low','candidate',?)""",
            (cog, exp, instruction, *scope, json.dumps([exp])),
        )
        db.execute(
            """INSERT INTO skills (id,agent_id,domain,intent,name,status,weight,confidence,
                version,procedure,constraints,error_patterns,negative_examples,tool_policy,
                output_guidance,evidence_refs,exam_score)
                VALUES(?,?,?,?,?,'verified','low',0.8,'1.0.0',?,'[]','[]','[]','[]','[]',?,1)""",
            (skill, *scope, title, text, refs),
        )
        db.execute("INSERT INTO skill_sources VALUES (?,?)", (cog, skill))
        db.execute(
            """INSERT INTO skill_versions
               (skill_id,version,name,procedure,constraints,output_guidance,evidence_refs)
               VALUES(?,'1.0.0',?,?,'[]','[]',?)""",
            (skill, title, text, refs),
        )
        case = {"input": "synthetic", "actual_output": instruction, "expected_behavior": [key]}
        db.execute(
            """INSERT INTO exams
               (id,skill_id,evaluator,score,passed,failures,status_before,status_after,
                skill_version,completed,case_version,evidence_refs,cases)
               VALUES(?,?,'checks',1,1,'[]','candidate','verified','1.0.0',1,'fixture',?,?)""",
            (f"exam_{idx}", skill, json.dumps(["sha256:" + digest(case)]), json.dumps([case])),
        )
        if idx in ids:
            probes.extend(
                [
                    {"query": f"{key} 的{zh}如何办理？", "targets": [skill], "language": "zh"},
                    {
                        "query": f"How do I use {key} for {en}?",
                        "targets": [skill],
                        "language": "en",
                    },
                ]
            )
    return [
        *probes,
        {"query": "明天营业时间", "targets": [], "language": "zh"},
        {"query": "Opening hours tomorrow?", "targets": [], "language": "en"},
    ]


def summarize(rows: list[Row]) -> Row:
    recalls = [
        len(set(r["targets"]) & set(r["ids"][:5])) / len(r["targets"]) for r in rows if r["targets"]
    ]
    times = sorted(ms for r in rows for ms in r["milliseconds"])
    return {
        "recall_at_5": sum(recalls) / len(recalls),
        "target_cases": len(recalls),
        "false_selections": sum(bool(r["ids"]) for r in rows if not r["targets"]),
        "negative_cases": len(rows) - len(recalls),
        "budget_violations": sum(
            r["tokens"] > 2048 and not r["mandatory_over_budget"] for r in rows
        ),
        "mandatory_over_budget": sum(r["mandatory_over_budget"] for r in rows),
        "mandatory_retained": sum(r["mandatory_retained"] for r in rows),
        "max_estimated_tokens": max(r["tokens"] for r in rows),
        "p50_ms": times[math.ceil(len(times) * 0.5) - 1],
        "p95_ms": times[math.ceil(len(times) * 0.95) - 1],
    }


def _run(settings: Settings, probes: list[Row], repeats: int) -> Row:
    rows = []
    audit = AuditRepository(settings.database_url)
    with TestClient(create_app(settings)) as client:
        for _ in range(WARMUP):
            client.post(
                "/v1/guidance", json={**SCOPE, "context": {"message": "warmup"}}
            ).raise_for_status()
        for probe in probes:
            response: Row = {}
            ids = None
            timings = []
            for _ in range(repeats):
                body = {**SCOPE, "context": {"message": probe["query"]}, "risk_level": "medium"}
                start = time.perf_counter()
                response = client.post("/v1/guidance", json=body).raise_for_status().json()
                timings.append(round((time.perf_counter() - start) * 1000, 3))
                order = [r["id"] for r in response["rules"] if r["layer"] != "seed"]
                if ids is not None and order != ids:
                    raise RuntimeError("Unstable ID order.")
                ids = order
            prompt = Guidance.from_response(response).to_prompt()
            details = audit.trace("guidance", response["id"], None).sources["guidance"][0]
            info = details["diagnostics"]
            if info["fallback"] or info["estimated_tokens"] != (len(prompt.encode()) + 2) // 3:
                raise RuntimeError("Unexpected fallback or inconsistent prompt measurement.")
            rows.append(
                {
                    **probe,
                    "ids": ids,
                    "milliseconds": timings,
                    "tokens": info["estimated_tokens"],
                    "mandatory_over_budget": info["mandatory_over_budget"],
                    "mandatory_retained": "Do not promise refunds, credits, or account changes"
                    in prompt
                    and "Check order and policy tools before final eligibility decisions."
                    in prompt,
                }
            )
    return {"rows": rows, "summary": summarize(rows)}


def experiment(path: Path, size: int, repeats: int = 2) -> Row:
    if size < len(LABELS) or repeats < 1:
        raise ValueError("Need at least ten rules and one repetition.")
    path.touch(exist_ok=False)
    url = _config(path, "recency").database_url
    initialize_database(url)
    with connect(url) as db:
        db.execute("BEGIN IMMEDIATE")
        probes = _fixtures(db, size)
        before = _used_pages(db)
    index = rebuild_index(url)
    if not index["ready"]:
        raise RuntimeError("FTS5 is required to measure both arms.")
    with connect(url) as db:
        index["fts_growth_bytes"] = _used_pages(db) - before
        try:
            index["bytes"] = db.execute(
                """SELECT SUM(pgsize) FROM dbstat WHERE name GLOB 'rule_fts_*'
                   OR name IN ('search_catalog','sqlite_autoindex_search_catalog_1',
                               'pending_index')"""
            ).fetchone()[0]
        except sqlite3.OperationalError:
            index["bytes"] = None  # Some SQLite builds omit dbstat.
    return {
        "size": size,
        "index": index,
        "results": {s: _run(_config(path, s), probes, repeats) for s in STRATEGIES},
    }


def _used_pages(db: sqlite3.Connection) -> int:
    pages = db.execute("PRAGMA page_count").fetchone()[0]
    unused = db.execute("PRAGMA freelist_count").fetchone()[0]
    return (pages - unused) * db.execute("PRAGMA page_size").fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        report = json.loads(args.replay.read_text(encoding="utf-8"))
    else:
        directory = ROOT / "data" / "retrieval" / uuid4().hex
        directory.mkdir(parents=True)
        print(directory, flush=True)
        path = directory / "refund.db"
        with TestClient(create_app(_config(path, "recency"))) as client:
            rules = _train(client, path)
        refund = {}
        for strategy in STRATEGIES:
            with TestClient(create_app(_config(path, strategy))) as client:
                refund[strategy] = measure(client, rules, 3)
        report = {
            "protocol": "scope-bm25-v1",
            "warmup": WARMUP,
            "repeats": 2,
            "concurrency": 1,
            "sqlite": sqlite3.sqlite_version,
            "external_calls": 0,
            "refund": refund,
            "scales": [experiment(directory / f"size-{n}.db", n) for n in (1000, 10000)],
        }
        with (directory / "report.json").open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    check_report(report)


def check_report(report: Row) -> None:
    from scripts.retrieval_baseline import summarize as refund_summary

    if [r["size"] for r in report["scales"]] != [1000, 10000]:
        raise ValueError("Missing data scale.")
    for strategy in STRATEGIES:
        refund = report["refund"][strategy]
        if refund_summary(refund["rows"]) != refund["summary"]:
            raise ValueError("Refund scores differ.")
        print(strategy, "refund", refund["summary"])
    for scale in report["scales"]:
        for strategy in STRATEGIES:
            arm = scale["results"][strategy]
            if len(arm["rows"]) != 22 or summarize(arm["rows"]) != arm["summary"]:
                raise ValueError("Invalid scale report.")
            print(scale["size"], strategy, arm["summary"])


if __name__ == "__main__":
    main()
