"""Controlled one-correction calibration. No selection on a donor model's answers."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import permutations
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from benchmark.growth import DATA, load_cases
from benchmark.local_models import ChoiceModel, fingerprint, server
from benchmark.transfer import Model, decide, digest
from sdk.python.agent_growth.guidance import Guidance
from server.config import Settings
from server.main import create_app

FILE = DATA.with_name("calibration.json")
Record = dict[str, Any]
ORDERS = tuple("".join(p) for p in permutations("012"))
ARMS = "ACSEP"
SYSTEM = "为虚构团队选择最合适的下一步。只回答一个选项字母。"
PLACEBO = "仅在整理纸质档案时，封面标明归档日期和保管人。电子档案保留版本编号。"


def bank() -> list[Record]:
    v1 = {c.id: c for c in load_cases()}
    cases = []
    seen = set()
    for key, initial, correction, *items in json.loads(FILE.read_text(encoding="utf8")):
        c = v1[key]
        if len(items) != 4 or len(c.actions) != 3 or not 0 < len(correction) <= 64:
            raise ValueError(f"Malformed calibration case {key}")
        for pair in (items[:2], items[2:]):
            if {item[0] for item in pair} != {c.default, c.target}:
                raise ValueError(f"Unbalanced case {key}")
        probes = [{"gold": gold, "task": task} for gold, task in items]
        for task in [initial, *(p["task"] for p in probes)]:
            if not task.strip() or task in seen or task in correction or correction in task:
                raise ValueError(f"Duplicate or leaked item {key}")
            seen.add(task)
        cases.append({**c.model_dump(exclude={"near", "far", "exception"}),
                      "initial": initial, "correction": correction, "probes": probes})
    if Counter(c["id"] for c in cases) != Counter(v1.keys()):
        raise ValueError("Missing or duplicated rule")
    return cases


def task_text(case: Record, p: Record, order: str) -> tuple[str, dict[str, str]]:
    labels = case["actions"] if p in case["probes"][:2] else case["far_actions"]
    keys = sorted(labels)
    codes = {c: keys[int(i)] for c, i in zip("ABC", order, strict=True)}
    lines = [f"{c}. {labels[k]}" for c, k in codes.items()]
    return "\n".join([p["task"], *lines]), codes


def prepare(client: TestClient, c: Record) -> list[Record]:
    scope = {"agent_id": c["id"], "intent": c["id"], "domain": c["domain"]}

    def fetch(i: int, phase: str) -> Record:
        body = {**scope, "risk_level": "medium", "task_id": f"{c['id']}.{i}",
                "run_id": f"{c['id']}.{i}.{phase}", "context": {"message": c["probes"][i]["task"]}}
        return client.post("/v1/guidance", json=body).raise_for_status().json()

    seeds = [fetch(i, "seed") for i in range(4)]
    exp = client.post("/v1/experiences", json={
        **scope, "risk_level": "medium", "user_input": c["initial"],
        "agent_output": c["actions"][c["default"]], "result_status": "corrected",
        "feedback": c["correction"], "event_id": c["id"] + ".feedback",
    }).raise_for_status().json()["experience_id"]
    entry = client.get("/v1/experiences/" + exp).raise_for_status().json()
    if entry["extraction_status"] != "succeeded" or len(entry["cognition_ids"]) != 1:
        raise ValueError("Expected one extracted correction")
    cid = entry["cognition_ids"][0]
    records = []
    for i, seed in enumerate(seeds):
        after = fetch(i, "learned")
        baseline = Guidance.from_response(seed).to_prompt()
        full = Guidance.from_response(after).to_prompt().replace(exp, "experience_1")
        full = full.replace(cid, "candidate_1")
        hit = any(rule["id"] == cid for rule in after["rules"])
        if any(rule["layer"] != "seed" for rule in seed["rules"]):
            raise ValueError("Non-seed guidance before writing")
        if c["initial"] in full + baseline or c["correction"] in baseline:
            raise ValueError("History leaked into calibration")
        if hit != (c["correction"] in full):
            raise ValueError("Cannot construct a matched placebo from this guidance format")
        placebo = full.replace(c["correction"], PLACEBO)
        if c["correction"][:14] in placebo:
            raise ValueError("Correction fragment in placebo")
        records.append({
            "hints": {"A": "", "C": c["correction"], "S": baseline, "E": full, "P": placebo},
            "seed_id": seed["id"], "guidance_id": after["id"], "candidate_returned": hit,
            "experience_id": exp, "candidate_id": cid,
        })
    return records


def collect(cases: list[Record], model: Model, db: Path) -> list[Record]:
    db.touch(exist_ok=False)
    settings = Settings(database_url=f"sqlite:///{db.resolve().as_posix()}",
                        llm_provider="deterministic",
                        seed_skills_dir=DATA.parents[1] / "templates" / "seed_skills")
    trials = []
    with TestClient(create_app(settings)) as client:
        for case in cases:
            snapshots = prepare(client, case)
            for index, snapshot in enumerate(snapshots):
                for order in ORDERS:
                    text, codes = task_text(case, case["probes"][index], order)
                    prefix = f"{case['id']}/{index}/{order}/"
                    arms = {}
                    for arm in sorted(ARMS, key=lambda a: digest(prefix + a)):
                        system = (SYSTEM + "\n" + snapshot["hints"][arm]).strip()
                        prompt = [{"role": "system", "content": system},
                                  {"role": "user", "content": text}]
                        arms[arm] = decide(model, prompt, codes)
                    trials.append({"id": case["id"], "index": index, "order": order,
                                   "arms": arms, "codes": codes, "snapshot": snapshot})
            print(case["id"], len(trials), flush=True)
    with closing(sqlite3.connect(db)) as conn:
        if conn.execute("SELECT COUNT(*) FROM experiences").fetchone()[0] != len(cases):
            raise RuntimeError("Unexpected number of experiences")
    return trials


def score(cases: list[Record], trials: list[Record]) -> Record:
    by_id = {c["id"]: c for c in cases}
    required = {(key, i, o) for key in by_id for i in range(4) for o in ORDERS}
    if len(cases) != len(by_id) or not required:
        raise ValueError("Invalid cohort")
    scores: dict[str, Counter[str]] = {arm: Counter() for arm in ARMS}
    snapshots = {}
    for t in trials:
        key = (t["id"], t["index"], t["order"])
        if key not in required or set(t["arms"]) != set(ARMS):
            raise ValueError("Unexpected or duplicate decision")
        required.remove(key)
        case = by_id[t["id"]]
        p = case["probes"][t["index"]]
        question, codes = task_text(case, p, t["order"])
        if t["codes"] != codes:
            raise ValueError("Incorrect option order")
        if snapshots.setdefault(key[:2], t["snapshot"]) != t["snapshot"]:
            raise ValueError("Guidance changed between permutations")
        hints = t["snapshot"]["hints"]
        if hints["A"] or hints["C"] != case["correction"] or set(hints) != set(ARMS):
            raise ValueError("Invalid control")
        if hints["P"] != hints["E"].replace(case["correction"], PLACEBO):
            raise ValueError("Invalid placebo")
        if (case["correction"] in hints["E"]) != t["snapshot"]["candidate_returned"]:
            raise ValueError("Unverified candidate exposure")
        for arm, decision in t["arms"].items():
            if any(other["correction"] in hints[arm] for other in cases
                   if other["id"] != case["id"] or arm in "ASP"):
                raise ValueError("Feedback leaked across arms or scopes")
            prompt = [{"role": "system", "content": (SYSTEM + "\n" + hints[arm]).strip()},
                      {"role": "user", "content": question}]
            if digest(json.dumps(prompt, ensure_ascii=False)) != decision["prompt_sha256"]:
                raise ValueError("Input mismatch")
            if decision["error"] is not None or decision["action"] not in case["actions"]:
                raise ValueError("Invalid model decision, no score")
            if decision["action"] == p["gold"]:
                scores[arm]["transfer" if p["gold"] == case["target"] else "exception"] += 1
                scores[arm][t["id"] + str(t["index"])] += 1
    if required:
        raise ValueError("Incomplete run, no score")
    total = 12 * len(cases)
    result: Record = {"rules": len(cases), "distinct_tasks": 4 * len(cases),
                      "per_class_decisions": total, "permutations": len(ORDERS)}
    for arm, s in scores.items():
        stable = [sum(s[k + str(i)] == 6 for i in range(4)) for k in by_id]
        result[arm] = {
            "transfer": s["transfer"], "exception": s["exception"],
            "balanced_pct": round(50 * (s["transfer"] + s["exception"]) / total, 2),
            "stable_correct": sum(stable), "rules_passed": stable.count(4),
        }
    for base in "ASCP":
        changes = {k: scores["E"][k] - scores[base][k] for k in ("transfer", "exception")}
        pp = round(50 * sum(changes.values()) / total, 2)
        result["E-" + base] = {**changes, "balanced_pp": pp}
    return result


def self_check(cases: list[Record], db: Path) -> Record:
    """Exercise the live AGL path, then inject known actions to test the scoring scale."""
    trials = collect(cases, lambda _prompt, codes: codes["A"], db)
    fixed = score(cases, trials)
    if any(fixed[a]["balanced_pct"] != 33.33 or fixed[a]["stable_correct"] for a in ARMS):
        raise ValueError("Letter bias detected")
    index = {c["id"]: c for c in cases}
    for t in trials:
        if not t["snapshot"]["candidate_returned"]:
            raise ValueError("Missing candidate for calibration")
        case = index[t["id"]]
        gold = case["probes"][t["index"]]["gold"]
        for arm, d in t["arms"].items():
            d["action"] = {"A": case["default"], "S": case["default"], "C": gold,
                           "P": case["target"], "E": gold}[arm]
    known = score(cases, trials)
    if [known[a]["balanced_pct"] for a in ARMS] != [50, 100, 50, 100, 50]:
        raise ValueError("Invalid scoring scale")
    if known["E"]["rules_passed"] != len(cases) or known["P"]["rules_passed"]:
        raise ValueError("Invalid stability scoring")
    return {"synthetic_only": True, "fixed_letter": fixed, "known_actions": known}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--target", type=Path)
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--case", choices=[c["id"] for c in bank()])
    args = parser.parse_args()
    if not args.self_check and (not args.server or not args.target):
        parser.error("Provide --self-check or both --server and --target")
    cases = [c for c in bank() if args.case is None or c["id"] == args.case]
    folder = DATA.parents[1] / "data" / "growth" / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    if args.self_check:
        result = self_check(cases, folder / "study.db")
        with (folder / "self-check.json").open("x", encoding="utf8") as out:
            json.dump(result, out, indent=2)
        print("Synthetic checks passed", len(cases), "rules")
        return 0
    files = {p.name: fingerprint(p) for p in (DATA, FILE, args.server, args.target)}
    with server(args.server, args.target, folder / "model.log") as client:
        trials = collect(cases, ChoiceModel(client), folder / "study.db")
    raw = {"protocol": "calibration-v2", "files": files, "trials": trials}
    with (folder / "trials.json").open("x", encoding="utf8") as out:
        json.dump(raw, out, ensure_ascii=False)
    result = score(cases, trials)
    with (folder / "score.json").open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
