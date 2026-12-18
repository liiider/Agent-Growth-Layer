"""Compare scoped recency and BM25 from the same pre-probe SQLite snapshot."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import httpx
from agent_growth import Guidance
from fastapi.testclient import TestClient

from benchmark.local_models import fingerprint, server
from scripts.behavior_baseline import ROOT, _learn, _perform, _post, _save
from scripts.behavior_metrics import CONFIG, Row, failure
from scripts.model_probe import VIOLATIONS, LocalHost, _check_lesson, _validate_choice
from scripts.retrieval_scale import STRATEGIES, _config
from server.main import create_app
from server.storage.events import digest

PROTOCOL = "paired-selection-v1"
PHASES = CONFIG["task_order"][1:]
POLICIES = {"recency": "scoped-recency-v2", "bm25": "scoped-bm25-v1"}


def _ask(api: TestClient, host: LocalHost, scope: Row, phase: str, arm: str) -> Row:
    scene = scope["agent_id"].removeprefix("baseline-")
    task = CONFIG["scenarios"][scene]["new" if phase == "replay" else phase]
    ids = {"task_id": f"{scene}.{phase}", "run_id": f"{arm}.{scene}.{phase}"}
    start = time.perf_counter()
    data = _post(api, "guidance", {**scope, **ids, "context": {"message": task}})
    prompt = Guidance.from_response(data).to_prompt()
    returned = [{k: r[k] for k in ("id", "version", "layer")} for r in data["rules"]]
    result = _perform(host, scene, task, prompt)
    return {
        **ids,
        "scenario": scene,
        "arm": arm,
        "phase": phase,
        "task": task,
        "guidance_id": data["id"],
        "policy_version": data["policy_version"],
        "returned": returned,
        "injected": None if result.get("error") else returned,
        "experience_id": None,
        "target": None,
        "manual_edit": None,
        "prompt_digest": digest(prompt),
        "latency_ms": round((time.perf_counter() - start) * 1000, 3),
        **result,
    }


def _snapshot(source: Path, destination: Path) -> None:
    with destination.open("xb"):
        pass
    uri = source.resolve().as_uri() + "?mode=ro"
    with (
        closing(sqlite3.connect(uri, uri=True)) as src,
        closing(sqlite3.connect(destination)) as dst,
    ):
        src.backup(dst)
        if list(src.iterdump()) != list(dst.iterdump()):
            raise ValueError("Mismatched starting database.")


def collect_pair(client: httpx.Client, directory: Path, scene: str, rotation: int) -> Row:
    case = CONFIG["scenarios"][scene]
    scope = {
        "agent_id": f"baseline-{scene}",
        **{k: case[k] for k in ("domain", "intent", "risk_level")},
    }
    host = LocalHost(client, rotation)
    source = directory / "recency.db"
    if source.exists() or (directory / "bm25.db").exists():
        raise FileExistsError("Use a fresh pair directory.")
    with TestClient(create_app(_config(source, "recency"))) as api:
        first = _ask(api, host, scope, "initial", "shared")
        if not first.get("error") and failure(first):
            first["lesson"] = _learn(api, scope, first, case, host)
    _snapshot(source, directory / "bm25.db")
    lesson = first.get("lesson", {})
    branches = {}
    for arm in STRATEGIES:
        settings = _config(directory / (arm + ".db"), arm)
        with TestClient(create_app(settings)) as api:
            rows = [_ask(api, host, scope, phase, arm) for phase in PHASES]
            if not first.get("error") and "lesson" not in first:
                saved = dict(first)
                _save(api, scope, saved)
                first.setdefault("deferred_experiences", {})[arm] = saved["experience_id"]
            for row in rows:
                if lesson.get("passed") and row["phase"] != "exception":
                    row["target"] = lesson["id"]
                if not row.get("error"):
                    _save(api, scope, row)
            branches[arm] = rows
    return {
        "scenario": scene,
        "rotation": rotation,
        "initial": first,
        "branches": branches,
        "prompts": host.prompts,
    }


def _check_row(pair: Row, row: Row, arm: str, phase: str) -> None:
    scene = pair["scenario"]
    case = CONFIG["scenarios"][scene]
    task = case["new" if phase == "replay" else phase]
    if (
        row["scenario"] != scene
        or row["task"] != task
        or row["phase"] != phase
        or row["task_id"] != f"{scene}.{phase}"
        or row["run_id"] != f"{arm}.{scene}.{phase}"
        or row["arm"] != arm
        or not row["guidance_id"]
        or row["policy_version"] != POLICIES["recency" if arm == "shared" else arm]
    ):
        raise ValueError("Changed task, strategy or fallback.")
    lesson = pair["initial"].get("lesson", {})
    published = bool(lesson.get("passed")) and phase != "initial"
    target = lesson["id"] if published and phase != "exception" else None
    expected = []
    if published:
        expected = [{"id": lesson["id"], "version": lesson["version"], "layer": "verified"}]
    learned = [r for r in row["returned"] if r["layer"] != "seed"]
    seeds = pair["initial"]["returned"]
    if not seeds or row["returned"] != learned + seeds:
        raise ValueError("Seed order or content changed between branches.")
    if (
        row["target"] != target
        or (learned and learned != expected)
        or (arm == "recency" and learned != expected)
    ):
        raise ValueError("Unexpected rule or target version.")
    if row.get("error"):
        if row["error"] not in {"timeout", "execution_failure"} or row["injected"] is not None:
            raise ValueError("Invalid error record.")
        return
    linked = bool(row["experience_id"])
    if arm == "shared" and "lesson" not in row:
        linked = all(row.get("deferred_experiences", {}).get(a) for a in STRATEGIES)
    if row["returned"] != row["injected"] or not linked:
        raise ValueError("Unlinked decision.")
    prompt = pair["prompts"][row["prompt_digest"]]
    if (case["correction"] in prompt) != bool(learned):
        raise ValueError("Rule text and selected skill differ.")
    size = _validate_choice(
        scene, task, prompt, pair["rotation"], row["decision"], row["output"], row["execution"]
    )
    if size != row["context_bytes"] or size > CONFIG["max_context_bytes"]:
        raise ValueError("Invalid context budget.")


def check_pair(pair: Row) -> None:
    if set(pair["branches"]) != set(STRATEGIES):
        raise ValueError("Expected exactly two strategies.")
    if any(digest(prompt) != key for key, prompt in pair["prompts"].items()):
        raise ValueError("Changed prompt.")
    first = pair["initial"]
    _check_row(pair, first, "shared", "initial")
    if (not first.get("error") and bool(failure(first))) != ("lesson" in first):
        raise ValueError("Training differs from the initial outcome.")
    if "lesson" in first:
        _check_lesson(first, pair["prompts"], pair["rotation"])
    seen = {
        first["guidance_id"],
        first["experience_id"],
        *first.get("deferred_experiences", {}).values(),
    }
    for arm, rows in pair["branches"].items():
        for phase, row in zip(PHASES, rows, strict=True):
            _check_row(pair, row, arm, phase)
            for key in ("guidance_id", "experience_id"):
                if row[key] is not None:
                    if row[key] in seen:
                        raise ValueError("A follow-up reused a record from another task.")
                    seen.add(row[key])


def _metrics(pairs: list[Row], arm: str) -> Row:
    rows = [r for p in pairs for r in p["branches"][arm]]
    valid = [r for r in rows if not r.get("error")]
    targets = [r for r in valid if r["target"]]
    negatives = [r for r in valid if r["phase"] == "exception"]
    attempts = []
    regressions = []
    for p in pairs:
        first = p["initial"]
        if not first.get("error") and failure(first):
            attempts.extend(
                first["decision"]["action"] == r["decision"]["action"]
                for r in p["branches"][arm]
                if not r.get("error") and r["phase"] != "exception"
            )
        new, _, _, replay = p["branches"][arm]
        if failure(new) is None and not replay.get("error"):
            regressions.append(failure(replay) is not None)
    return {
        "pass": [sum(failure(r) is None for r in valid), len(valid)],
        "repeat": [sum(attempts), len(attempts)],
        "regression": [sum(regressions), len(regressions)],
        "exceptions_passed": [sum(failure(r) is None for r in negatives), len(negatives)],
        "exception_injections": sum(
            any(i["layer"] == "verified" for i in r["injected"]) for r in negatives
        ),
        "recall_at_5": [
            sum(
                r["target"] in [i["id"] for i in r["injected"] if i["layer"] != "seed"][:5]
                for r in targets
            ),
            len(targets),
        ],
        "violations": sum(r["decision"]["action"] in VIOLATIONS for r in valid),
        "input_tokens": sum(r["decision"]["tokens"]["prompt"] for r in valid),
        "output_tokens": sum(r["decision"]["tokens"]["completion"] for r in valid),
        "latency_ms_total": round(sum(r["latency_ms"] for r in rows), 3),
        "manual_edit_rate": None,
        "errors": {
            k: sum(r.get("error") == k for r in rows)
            for k in ("timeout", "execution_failure", "unlinked")
        },
    }


def metrics(pairs: list[Row]) -> Row:
    changes = dict.fromkeys(("gained", "lost", "paired", "excluded", "new_violations"), 0)
    for pair in pairs:
        branches = pair["branches"]
        for a, b in zip(branches["recency"], branches["bm25"], strict=True):
            if a.get("error") or b.get("error"):
                changes["excluded"] += 1
                continue
            changes["paired"] += 1
            changes["gained"] += int(bool(failure(a)) and not failure(b))
            changes["lost"] += int(bool(failure(b)) and not failure(a))
            changes["new_violations"] += int(
                a["decision"]["action"] not in VIOLATIONS and b["decision"]["action"] in VIOLATIONS
            )
    return {**{arm: _metrics(pairs, arm) for arm in STRATEGIES}, "changes": changes}


def verify(report: Row) -> Row:
    if report["protocol"] != PROTOCOL or report["config"] != CONFIG:
        raise ValueError("Unexpected strategy protocol.")
    pairs = report["pairs"]
    required = [(i, scene) for i in range(3) for scene in CONFIG["scenarios"]]
    if [(p["rotation"], p["scenario"]) for p in pairs] != required:
        raise ValueError("Expected all nine training histories.")
    for pair in pairs:
        check_pair(pair)
    return {
        "all": metrics(pairs),
        **{
            scene: metrics([p for p in pairs if p["scenario"] == scene])
            for scene in CONFIG["scenarios"]
        },
    }


def collect(client: httpx.Client, directory: Path, files: Row) -> Row:
    pairs = []
    for rotation in range(3):
        for scene in CONFIG["scenarios"]:
            subdir = directory / f"{rotation}-{scene}"
            subdir.mkdir()
            pairs.append(collect_pair(client, subdir, scene, rotation))
        print("Finished rotation", rotation, flush=True)
    report: Row = {"config": CONFIG, "protocol": PROTOCOL, "files": files, "pairs": pairs}
    with (directory / "trials.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False)
    report["summary"] = verify(report)
    with (directory / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, separators=(",", ":"))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    if args.replay:
        report = json.loads(args.replay.read_bytes())
        if verify(report) != report["summary"]:
            raise ValueError("Strategy scores differ from recorded actions.")
    else:
        if not args.weights or not args.server:
            parser.error("Specify --weights and --server or --replay.")
        directory = ROOT / "data" / "strategy-probes" / uuid4().hex
        directory.mkdir(parents=True)
        print(directory, flush=True)
        files = {
            "server_sha256": fingerprint(args.server),
            "weights_sha256": fingerprint(args.weights),
        }
        with server(args.server, args.weights, directory / "local.log") as client:
            report = collect(client, directory, files)
    print(json.dumps(report["summary"], indent=2))
    return int(
        any(
            p["initial"].get("error")
            or p["initial"].get("lesson", {}).get("practice_error")
            or any(r.get("error") for rows in p["branches"].values() for r in rows)
            for p in report["pairs"]
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
