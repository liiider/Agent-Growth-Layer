"""Paired cross-model evaluation on the one-correction benchmark."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import ExitStack, closing
from importlib.metadata import version
from pathlib import Path
from string import ascii_uppercase
from typing import Any, Protocol
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from benchmark.growth import DATA, Scenario, load_cases
from benchmark.local_models import ChoiceModel, fingerprint, server
from benchmark.memory_arm import LocalMemory
from sdk.python.agent_growth.guidance import Guidance
from server.config import Settings
from server.main import create_app

Record = dict[str, Any]
Messages = list[dict[str, str]]
Model = Callable[[Messages, dict[str, str]], str]
KINDS = ("near", "far", "exception")
SYSTEM = (
    "为虚构团队选择下一步。按给出的特殊规则判断适用条件，"
    "无适用规则或遇到例外时按常规操作。只回答一个选项字母。"
)


class Memory(Protocol):
    def add(self, scope: str, correction: str) -> None: ...
    def search(self, scope: str, question: str) -> str: ...


def validate_models(source_digest: str, target_digest: str) -> None:
    if source_digest == target_digest:
        raise ValueError("Cross-model testing requires different model weights.")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def render_question(case: Scenario, kind: str, rotation: int = 0) -> tuple[str, dict[str, str]]:
    if kind not in ("initial", *KINDS) or len(case.actions) > 26:
        raise ValueError("Invalid task or choice count")
    labels = case.far_actions if kind == "far" else case.actions
    keys = sorted(labels, key=lambda key: digest(f"{case.id}/{kind}/{key}"))
    if not 0 <= rotation < len(keys):
        raise ValueError("Invalid option rotation")
    keys = keys[rotation:] + keys[:rotation]
    codes = dict(zip(ascii_uppercase[:len(keys)], keys, strict=True))
    regular = ascii_uppercase[keys.index(case.default)]
    options = "\n".join(f"{code}. {labels[key]}" for code, key in codes.items())
    return f"任务：{getattr(case, kind)}\n{options}\n常规操作为 {regular}。", codes


def messages(task: str, hint: str = "") -> Messages:
    return [{"role": "system", "content": (SYSTEM + "\n" + hint).strip()},
            {"role": "user", "content": task}]


def decide(model: Model, prompt: Messages, codes: dict[str, str]) -> Record:
    result: Record = {"prompt_sha256": digest(json.dumps(prompt, ensure_ascii=False))}
    try:
        action = model(prompt, codes)
        if action not in codes.values():
            raise ValueError("Unknown action")
        result.update(action=action, error=None)
    except (ValueError, httpx.HTTPError) as exc:
        result.update(action=None, error=type(exc).__name__)
    return result


def guidance(client: TestClient, scope: dict[str, str], case: Scenario,
             kind: str, stage: str) -> Record:
    response = client.post("/v1/guidance", json={
        **scope, "task_id": f"{case.id}.{kind}", "run_id": f"{case.id}.{kind}.{stage}",
        "context": {"message": getattr(case, kind)}, "risk_level": "medium",
    }).raise_for_status().json()
    if stage == "seed" and any(r["layer"] != "seed" for r in response["rules"]):
        raise RuntimeError("Contaminated seed control")
    return {"id": response["id"], "rules": response["rules"],
            "policy_version": response["policy_version"],
            "prompt": Guidance.from_response(response).to_prompt()}


def study_case(client: TestClient, case: Scenario, source: Model, target: Model,
               memory: Memory | None, offset: int) -> Record:
    initial, initial_codes = render_question(case, "initial")
    start = decide(source, messages(initial), initial_codes)
    status = {case.default: "corrected", case.target: "correct", None: "invalid"}
    row: Record = {"id": case.id, "domain": case.domain, "start": start, "probes": [],
                   "status": status.get(start["action"], "other_error")}
    if row["status"] != "corrected":
        return row

    scope = {"agent_id": case.id, "domain": case.domain, "intent": case.id}
    seeds = {kind: guidance(client, scope, case, kind, "seed") for kind in KINDS}
    created = client.post("/v1/experiences", json={
        **scope, "user_input": case.initial, "agent_output": case.actions[start["action"]],
        "feedback": case.correction, "result_status": "corrected", "risk_level": "medium",
        "event_id": f"{case.id}.correction",
    }).raise_for_status().json()
    key = created["experience_id"]
    exp = client.get(f"/v1/experiences/{key}").raise_for_status().json()
    if exp["extraction_status"] != "succeeded" or len(exp["cognition_ids"]) != 1:
        raise RuntimeError(f"{case.id}: expected exactly one extracted correction")
    candidate = exp["cognition_ids"][0]
    row.update(experience_id=key, cognition_id=candidate)
    if memory:
        memory.add(case.id, case.correction)
    previous = next(code for code, action in initial_codes.items() if action == start["action"])
    for kind in KINDS:
        task, codes = render_question(case, kind)
        guide = guidance(client, scope, case, kind, "learned")
        hint = guide["prompt"].replace(key, "experience_1").replace(candidate, "candidate_1")
        seed = seeds[kind]
        if case.initial in hint or case.correction in seed["prompt"]:
            raise RuntimeError("Unexpected history in guidance")
        arms = {
            "A": messages(task),
            "B": [*messages(initial), {"role": "assistant", "content": previous},
                  {"role": "user", "content": "人工纠正：" + case.correction + "\n" + task}],
            "C": messages(task, case.correction),
            "S": messages(task, seed["prompt"]),
            "E": messages(task, hint),
        }
        recall = None
        if memory:
            recall = memory.search(case.id, getattr(case, kind))
            if recall and recall != case.correction:
                raise RuntimeError("Mem0 returned unrelated memory")
            arms.update(D=messages(task, recall), F=messages(task, hint + "\n" + recall))
        decisions = {}
        for arm in sorted(arms, key=lambda name: digest(f"{case.id}/{kind}/{name}")):
            decisions[arm] = {"call": offset, **decide(target, arms[arm], codes)}
            offset += 1
        row["probes"].append({
            "kind": kind, "arms": decisions, "codes": codes, "seed": seed, "learned": guide,
            "memory_hit": None if recall is None else bool(recall),
            "expected": case.default if kind == "exception" else case.target,
            "original_error": case.default,
            "candidate_returned": any(r["id"] == candidate for r in guide["rules"]),
        })
    return row


def experiment(cases: list[Scenario], source: Model, target: Model, db: Path,
               memory: Memory | None = None) -> list[Record]:
    db.touch(exist_ok=False)
    settings = Settings(
        database_url=f"sqlite:///{db.resolve().as_posix()}", llm_provider="deterministic",
        seed_skills_dir=DATA.parents[1] / "templates" / "seed_skills",
    )
    rows = []
    offset = 0
    with TestClient(create_app(settings)) as client:
        for case in cases:
            row = study_case(client, case, source, target, memory, offset)
            offset += sum(len(p["arms"]) for p in row["probes"])
            print(case.id, row["status"], offset, flush=True)
            rows.append(row)
    with closing(sqlite3.connect(db)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
    if count != sum(row["status"] == "corrected" for row in rows):
        raise RuntimeError("Unexpected training exposure")
    return rows


def compare(rows: list[Record], before: str, after: str) -> Record:
    probes = [p for row in rows for p in row["probes"]]
    results = {}
    for kind in (*KINDS, "transfer", "all"):
        kinds = {"transfer": KINDS[:2], "all": KINDS}.get(kind, (kind,))
        pool = [p for p in probes if p["kind"] in kinds]
        pairs = [p for p in pool if all(
            p["arms"].get(a, {}).get("action") is not None for a in (before, after)
        )]
        scores = [(p["arms"][before]["action"] == p["expected"],
                   p["arms"][after]["action"] == p["expected"]) for p in pairs]
        wins = scores.count((False, True))
        losses = scores.count((True, False))
        result = {"paired": len(pairs), "missing": len(pool) - len(pairs),
                  "wins": wins, "losses": losses,
                  "delta_pp": round(100 * (wins - losses) / len(pairs), 2) if pairs else None}
        for name, arm in (("before", before), ("after", after)):
            result[f"correct_{name}"] = sum(
                p["arms"][arm]["action"] == p["expected"] for p in pairs
            )
            if kind in ("near", "far", "transfer"):
                result[f"repeat_{name}"] = sum(
                    p["arms"][arm]["action"] == p["original_error"] for p in pairs
                )
        results[kind] = result
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("server", "source", "target"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--embedding", type=Path, help="Enable Mem0 arms D and F")
    cases = load_cases()
    parser.add_argument("--case", choices=[case.id for case in cases])
    args = parser.parse_args()
    files = {k: {"name": v.name, "sha256": fingerprint(v)}
             for k, v in vars(args).items() if isinstance(v, Path)}
    validate_models(files["source"]["sha256"], files["target"]["sha256"])
    if args.case:
        cases = [case for case in cases if case.id == args.case]
    folder = DATA.parents[1] / "data" / "growth" / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    with ExitStack() as stack:
        def launch(role: str) -> httpx.Client:
            return stack.enter_context(server(
                args.server, getattr(args, role), folder / (role + ".log"),
                embed=role == "embedding",
            ))

        source, target = ChoiceModel(launch("source")), ChoiceModel(launch("target"))
        memory = None
        if args.embedding:
            memory = LocalMemory(folder, launch("embedding"))
            stack.callback(memory.close)
        rows = experiment(cases, source, target, folder / "study.db", memory)
    contrasts = ["BA", "CA", "SA", "EA", "ES", "EC"]
    if memory:
        contrasts += ["DA", "ED", "FD", "FE", "FA"]
    report: Record = {
        "protocol": "cross-model-v1", "files": files, "dataset_sha256": fingerprint(DATA),
        "mem0ai": version("mem0ai") if memory else None,
        "initial": dict(Counter(row["status"] for row in rows)),
        "contrasts": {f"{a}-{b}": compare(rows, b, a) for a, b in contrasts}, "cases": rows,
    }
    with (folder / "report.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return int(not report["initial"].get("corrected") or report["initial"].get("invalid", 0) > 0
               or any(c["all"]["missing"] for c in report["contrasts"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
