"""One-correction transfer study. A probe never writes a new experience."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any, NotRequired, Self, TypedDict
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, model_validator

from sdk.python.agent_growth.guidance import Guidance
from server.config import Settings
from server.core.llm import ChatClient, build_chat_client
from server.main import create_app

DATA = Path(__file__).with_name("one_correction.json")
Agent = Callable[[str, dict[str, str], str, str], str]


class Decision(TypedDict):
    task_id: str
    run_id: str
    guidance_id: str
    policy_version: str
    rules: list[dict[str, object]]
    prompt_sha256: str
    action: str | None
    error: str | None


class Probe(TypedDict):
    kind: str
    before: Decision
    after: Decision
    expected: str
    original_error: str
    candidate_returned: bool


class Trial(TypedDict):
    id: str
    domain: str
    initial: str
    start: Decision
    experience_id: NotRequired[str]
    cognition_id: NotRequired[str]
    probes: list[Probe]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)

    id: str = Field(pattern=r"^[a-z_]{1,48}$")
    domain: str
    actions: dict[str, str] = Field(min_length=3)
    far_actions: dict[str, str]
    default: str
    target: str
    initial: str
    correction: str
    near: str
    far: str
    exception: str

    @model_validator(mode="after")
    def validate_protocol(self) -> Self:
        if len({self.initial, self.near, self.far, self.exception}) != 4:
            raise ValueError("Training and probe tasks must be distinct.")
        if self.default == self.target or not {self.default, self.target} <= self.actions.keys():
            raise ValueError("Two different known actions are required.")
        if self.far_actions.keys() != self.actions.keys():
            raise ValueError("The paraphrased choices must represent the same actions.")
        labels = set(self.actions.values()) | set(self.far_actions.values())
        if len(labels) != 2 * len(self.actions):
            raise ValueError("Ambiguous action labels.")
        if any(label in self.correction for label in self.far_actions.values()):
            raise ValueError("A paraphrased choice was copied into the correction.")
        return self


def load_cases() -> list[Scenario]:
    rows = [Scenario.model_validate(item) for item in json.loads(DATA.read_text(encoding="utf8"))]
    if not rows or len({row.id for row in rows}) != len(rows):
        raise ValueError("Expected unique, nonempty scenarios.")
    return rows


def lexical_agent(task: str, actions: dict[str, str], default: str, prompt: str) -> str:
    """A deliberately simple offline control, not a language model."""
    def pairs(text: str) -> set[tuple[str, str]]:
        return set(zip(text, text[1:], strict=False))

    words = pairs(task) | pairs(prompt)
    scores = {k: len(pairs(label) & words) for k, label in actions.items()}
    # Prefer the ordinary workflow on weak evidence or a tie.
    best = max(scores.values())
    winners = [k for k, v in scores.items() if v == best]
    return winners[0] if best >= 2 and len(winners) == 1 else default


def model_agent(client: ChatClient) -> Agent:
    def decide(task: str, actions: dict[str, str], default: str, prompt: str) -> str:
        result = client.complete_json([
            {"role": "system", "content": (
                '为虚构团队选择下一步操作，只返回 JSON {"action":"操作键名"}。'
                "按任务条件判断指导是否适用，无适用的特殊流程时使用常规操作。"
                "不执行操作。\n" + prompt
            )},
            {"role": "user", "content": json.dumps(
                {"任务": task, "操作": actions, "常规操作": default}, ensure_ascii=False
            )},
        ])
        return result.get("action", "")
    return decide


def _trial(client: TestClient, case: Scenario, agent: Agent) -> Trial:
    scope = {"domain": case.domain, "intent": case.id, "agent_id": case.id}

    def ask(kind: str, arm: str) -> Decision:
        task = getattr(case, kind)
        request = {
            **scope, "task_id": f"{case.id}.{kind}", "run_id": f"{case.id}.{kind}.{arm}",
            "context": {"message": task}, "risk_level": "medium",
        }
        guide = client.post("/v1/guidance", json=request).raise_for_status().json()
        prompt = Guidance.from_response(guide).to_prompt()
        if arm != "after" and any(r["layer"] != "seed" for r in guide["rules"]):
            raise RuntimeError("Uncorrected control was contaminated.")
        try:
            options = case.far_actions if kind == "far" else case.actions
            action = agent(task, dict(sorted(options.items())), case.default, prompt)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            action = None
            error = type(exc).__name__
        else:
            error = None if isinstance(action, str) and action in case.actions else "invalid_action"
        return {
            "task_id": guide["task_id"], "run_id": guide["run_id"],
            "guidance_id": guide["id"], "policy_version": guide["policy_version"],
            "rules": guide["rules"], "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "action": None if error else action, "error": error,
        }

    initial = ask("initial", "start")
    status = {case.default: "corrected", case.target: "correct", None: "invalid"}
    action = initial["action"]
    row: Trial = {
        "id": case.id, "domain": case.domain, "probes": [], "start": initial,
        "initial": status.get(action, "other_error"),
    }
    if action is None or action != case.default:
        return row

    # Run controls before learning. No action or history is passed between calls.
    kinds = ("near", "far", "exception")
    controls = {kind: ask(kind, "before") for kind in kinds}
    payload = {
        **scope, "user_input": case.initial, "agent_output": case.actions[action],
        "feedback": case.correction, "result_status": "corrected", "risk_level": "medium",
        "event_id": f"{case.id}.correction",
        **{k: initial[k] for k in ("task_id", "run_id", "guidance_id")},
        "injected_rules": [{k: rule[k] for k in ("id", "version")} for rule in initial["rules"]],
    }
    created = client.post("/v1/experiences", json=payload).raise_for_status().json()
    key = created["experience_id"]
    # In-process TestClient waits for FastAPI BackgroundTasks to finish.
    exp = client.get(f"/v1/experiences/{key}").raise_for_status().json()
    if exp["extraction_status"] != "succeeded" or len(exp["cognition_ids"]) != 1:
        raise RuntimeError(f"{case.id}: expected exactly one extracted correction.")
    row["experience_id"] = key
    cognition_id = exp["cognition_ids"][0]
    row["cognition_id"] = cognition_id
    for kind in kinds:
        after = ask(kind, "after")
        row["probes"].append({
            "kind": kind, "before": controls[kind], "after": after,
            "expected": case.default if kind == "exception" else case.target,
            "original_error": case.default,
            "candidate_returned": any(r["id"] == cognition_id for r in after["rules"]),
        })
    return row


def run(cases: list[Scenario], agent: Agent, db: Path) -> list[Trial]:
    db.touch(exist_ok=False)
    settings = Settings(
        database_url=f"sqlite:///{db.resolve().as_posix()}", llm_provider="deterministic",
        seed_skills_dir=DATA.parents[1] / "templates" / "seed_skills",
    )
    with TestClient(create_app(settings)) as client:
        rows = [_trial(client, case, agent) for case in cases]
    with closing(sqlite3.connect(db)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
    if count != sum(row["initial"] == "corrected" for row in rows):
        raise RuntimeError("Unexpected training exposure.")
    return rows


def _transfer(paired: list[Probe]) -> dict[str, float | None]:
    fixed = sum(
        p["before"]["action"] == p["original_error"] and p["after"]["action"] == p["expected"]
        for p in paired
    )
    stats: dict[str, float | None] = {"paired": len(paired), "fixed": fixed}
    for arm in ("before", "after"):
        repeat = sum(p[arm]["action"] == p["original_error"] for p in paired)
        passed = sum(p[arm]["action"] == p["expected"] for p in paired)
        stats[f"repeat_{arm}"] = repeat
        stats[f"repeat_rate_{arm}"] = repeat / len(paired) if paired else None
        stats[f"passed_{arm}"] = passed
        stats[f"other_errors_{arm}"] = len(paired) - passed - repeat
    stats["repair_rate"] = fixed / stats["repeat_before"] if stats["repeat_before"] else None
    return stats


def strict_pass(row: Trial) -> bool:
    return len(row["probes"]) == 3 and all(
        p["before"]["action"] == p["original_error"] and p["after"]["action"] == p["expected"]
        for p in row["probes"]
    )


def summary(rows: list[Trial]) -> dict[str, Any]:
    probes = [p for row in rows for p in row["probes"]]
    valid = [p for p in probes if not p["before"]["error"] and not p["after"]["error"]]
    paired = [p for p in valid if p["kind"] != "exception"]
    exceptions = [p for p in valid if p["kind"] == "exception"]
    previously_correct = [p for p in exceptions if p["before"]["action"] == p["expected"]]
    return {
        "initial": dict(Counter(row["initial"] for row in rows)),
        "invalid_pairs": len(probes) - len(valid),
        **_transfer(paired),
        "near": _transfer([p for p in paired if p["kind"] == "near"]),
        "far": _transfer([p for p in paired if p["kind"] == "far"]),
        "strict_pass": sum(strict_pass(row) for row in rows),
        "candidate_missing": sum(not p["candidate_returned"] for p in probes),
        "exceptions": len(exceptions),
        "exceptions_correct_before": len(previously_correct),
        "exception_regressions": sum(
            p["after"]["action"] != p["expected"] for p in previously_correct
        ),
    }


def main() -> int:
    cases = load_cases()
    parser = argparse.ArgumentParser(description="One correction, two transfers and one exception")
    parser.add_argument("--case", choices=[case.id for case in cases])
    parser.add_argument("--agent", choices=["lexical", "llm"], default="lexical")
    args = parser.parse_args()
    if args.case:
        cases = [case for case in cases if case.id == args.case]
    agent, model = lexical_agent, None
    if args.agent == "llm":
        settings = Settings()
        client = build_chat_client(settings)
        if client is None:
            parser.error("Configure AGL_LLM_PROVIDER=openai_compatible to run --agent llm.")
        agent, model = model_agent(client), settings.llm_model

    folder = DATA.parents[1] / "data" / "growth" / uuid4().hex
    folder.mkdir(parents=True)
    print(f"Agent: {args.agent}. Artifacts: {folder}", flush=True)
    rows = run(cases, agent, folder / "study.db")
    stats = summary(rows)
    report = {
        "protocol": "one-correction-v2", "agent": args.agent, "model": model,
        "dataset_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
        "summary": stats, "cases": rows,
        "by_domain": {
            domain: summary([row for row in rows if row["domain"] == domain])
            for domain in sorted({case.domain for case in cases})
        },
    }
    with (folder / "report.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(stats, indent=2))
    return 1 if stats["invalid_pairs"] or stats["initial"].get("invalid") else 0


if __name__ == "__main__":
    raise SystemExit(main())
