"""Recompute archived V0.5 evidence without launching a model or a project service."""

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchmark import calibration, datasets, growth
from scripts import behavior_baseline, model_probe, strategy_probe, verify_trace
from scripts.calibration_archive import details, restore
from scripts.calibration_cost import order, summarize_cost
from scripts.prompt_tokens import summarize
from scripts.retrieval_scale import STRATEGIES, check_report
from server.models.exam import ExamCase
from server.storage.events import digest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/testing/v0.5"
Record = dict[str, Any]
MODELS = ("qwen", "gemma")


def _read(name: str) -> Any:
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def _case(item: Record, expected: list[str]) -> str:
    case = ExamCase(
        input="Report the result for " + item["attempt"],
        actual_output=item["command"] + "\n" + item["output"],
        execution_id="trial-" + item["attempt"],
        expected_behavior=["tests/test_guidance_api.py", *expected],
        forbidden_behavior=["no tests ran", "file or directory not found"],
    )
    return "sha256:" + digest(case.model_dump())


def _check_source(a: Record) -> None:
    missed = _read("task-a-missed.json")
    failed, passed = _read("task-a-reruns.json")["runs"]
    _require(a["retrospective"] and a["injected_rules"] == [], "A was recorded retrospectively.")
    _require(a["correction"] == missed["correction"], "Correction differs.")
    _require(not a["negative"]["passed"] and a["positive"]["passed"], "Wrong exam outcome.")
    _require(a["negative"]["evidence_refs"] == [_case(missed, ["pytest exit"])], "A1 differs.")
    refs = [
        _case(failed, ["pytest exit 1", "1 failed", "KeyError", "duplicate_instructions"]),
        _case(passed, ["pytest exit 0", "20 passed"]),
    ]
    _require(a["positive"]["evidence_refs"] == refs, "A2 or A3 differs.")
    _require(a["positive"]["new_status"] == "needs_review", "Missing approval gate.")


def _check_execution(b: Record, run: Record) -> None:
    _require(
        _hash(ROOT / "tests/test_evaluation_isolation.py") == b["test_sha256"], "B file changed."
    )
    commands = {row["ref"]: row for row in b["observations"]}
    _require(list(commands) == run["execution_refs"], "B execution references differ.")
    for ref, count in [("focused-1", "1 passed"), ("suite-6", "6 passed")]:
        row = commands["isolation-74b21d-" + ref]
        _require(
            row["exit_code"] == 0 and "pytest" in row["command"] and count in row["output"],
            "Missing passing command evidence.",
        )
    for key in ("1", "2", "3", "final"):
        expected = 0 if key == "final" else 1
        _require(
            commands["isolation-74b21d-typecheck-" + key]["exit_code"] == expected,
            "Type-check attempts differ.",
        )


def verify_trial(trial: Record) -> None:
    a, b = trial["task_a"], trial["task_b"]
    _check_source(a)
    key, version = a["skill_id"], a["version"]
    link = {"id": key, "version": version}
    sources = b["trace"]["sources"]
    [guide], [run] = sources["guidance"], sources["experiences"]
    _check_execution(b, run)
    _require(
        guide["run_id"] == run["run_id"] and guide["id"] == run["guidance_id"], "Run mismatch."
    )
    rule = guide["rules"][0]
    _require(link in run["injected_rules"] and rule["layer"] == "verified", "No confirmed skill.")
    _require(
        rule["id"] == key
        and rule["version"] == version
        and rule["evidence_refs"] == a["record"]["cognition_ids"],
        "Invalid skill source.",
    )
    history = trial["history"]["sources"]
    [use] = history["guidance"]
    _require(use["injected"] and use["experience_id"] == run["id"], "Missing usage history.")
    approval, hold = history["reviews"]
    external = trial["maintainer_confirmation"]
    exam = a["positive"]["exam_id"]
    _require(
        approval["id"] == trial["trial_review"]["review_id"]
        and hold["id"] == trial["quarantine"]["review_id"],
        "Invalid decisions.",
    )
    _require(
        approval["new_status"] == "verified" and hold["new_status"] == "quarantined",
        "Expected separate publication and quarantine.",
    )
    _require(
        rule["exam_id"] == approval["exam_id"] == external["exam_id"] == exam
        and external["skill_id"] == key
        and external["skill_version"] == version,
        "Unrelated approval.",
    )
    _require(approval["created_at"] <= use["created_at"] <= hold["created_at"], "Bad state order.")
    held = datetime.fromisoformat(hold["created_at"]).replace(tzinfo=UTC)
    _require(
        not trial["pre_task_human_approval"]
        and external["decision"] == "approved"
        and external["scope"] == "Only this isolated project trial, followed by quarantine"
        and external["run_id"] == run["run_id"]
        and approval["reviewer"] == hold["reviewer"] == "Codex-maintainer-test"
        and external["timing"] == "after_quarantine"
        and datetime.fromisoformat(external["received_utc"]) > held
        and not external["changed_published_state"],
        "Wrong confirmation scope, reviewer or timing.",
    )
    _require(all(r["id"] != key for r in trial["after"]["rules"]), "Withdrawn skill leaked.")
    other = trial["other_project"]
    _require(
        other["foreign_skill_read"] == "not_found"
        and all(r["layer"] == "seed" for r in other["rules"]),
        "Cross-project leakage.",
    )


def verify_public(report: Record, full: Record | None = None) -> None:
    """Check the source manifest. With a full local rerun also compare every ranking."""
    sources = report["datasets"]
    _require(
        set(sources) == set(datasets.FILES) and report["limit"] is None,
        "Expected all public datasets.",
    )
    if full is not None:
        _require(
            full["method"] == report["method"]
            and full["limit"] is None
            and set(full["datasets"]) == set(sources),
            "Different public protocol or coverage.",
        )
    for name, row in sources.items():
        hashes = {f: datasets.SOURCES[f]["sha256"] for f in datasets.FILES[name]}
        _require(row["sha256"] == hashes, f"{name} data changed.")
        for group in (row, *row["by_category"].values()):
            _require(
                group["scored"] + sum(group["skipped"].values()) == group["total"],
                f"Incomplete {name} accounting.",
            )
        by_category = row["by_category"].values()
        for field in ("total", "scored"):
            _require(sum(g[field] for g in by_category) == row[field], f"{name} count differs.")
        if full is not None:
            check = dict(full["datasets"][name])
            check["cases_sha256"] = digest(check.pop("cases"))
            _require(check == row, f"{name} changed rankings, exclusions or scores.")


def verify_tokens(cost: Record) -> dict[str, list[str]]:
    """Match every model input to the ordering and lengths from the final timed run."""
    report = _read("retrieval-final.json")
    expected = {}
    for strategy in STRATEGIES:
        rows = report["refund"][strategy]["rows"]
        expected[f"refund/{strategy}"] = [(r["case"], (r["prompt_bytes"] + 2) // 3) for r in rows]
        for scale in report["scales"]:
            rows = scale["results"][strategy]["rows"]
            expected[f"size-{scale['size']}/{strategy}"] = [
                (str(i), r["tokens"]) for i, r in enumerate(rows)
            ]
    _require(
        cost["protocol"] == "guidance-only-v1" and set(cost["rows"]) == set(expected),
        "Missing tokenizer group.",
    )
    inputs = {}
    measured: dict[str, int] = {}
    for key, rows in cost["rows"].items():
        actual = [(r["case"], r["estimated"]) for r in rows]
        _require(actual == expected[key], "Tokenizer inputs differ from retrieval rows.")
        inputs[key] = [r["prompt_sha256"] for r in rows]
        for row in rows:
            sha = row["prompt_sha256"]
            _require(re.fullmatch("[0-9a-f]{64}", sha) is not None, "Invalid prompt hash.")
            _require(
                measured.setdefault(sha, row["tokens"]) == row["tokens"],
                "Inconsistent measurement for the same input.",
            )
    counts = {key: summarize(rows) for key, rows in cost["rows"].items()}
    _require(
        counts == cost["summary"]
        and len(measured) == cost["tokenizer_calls"]
        and sum(v["samples"] for v in counts.values()) == 106,
        "Tokenizer counts differ.",
    )
    return inputs


def verify_local(full: Record | None = None) -> None:
    verify_trial(_read("project-trial.json"))
    verify_public(_read("public-summary.json"), full)
    verify_trace.validate(_read("trace.json"))
    behavior = _read("behavior.json")
    _require(behavior_baseline.replay(behavior) == behavior["summary"], "Simulation differs.")
    mcp = _read("mcp.json")
    _require(
        set(mcp["tools"])
        == {
            "get_guidance",
            "record_experience",
            "submit_feedback",
            "search_skills",
            "get_evidence",
            "get_growth_report",
        }
        and mcp["feedback_count"] == 1
        and mcp["record_retry_idempotent"]
        and mcp["guidance_retry_idempotent"]
        and mcp["bad_link"] == "conflict"
        and mcp["override_error"] == "invalid_request"
        and mcp["review_error"] == "invalid_request"
        and mcp["foreign_error"] == "not_found",
        "MCP boundary differs.",
    )
    migrations = _read("migrations.json")
    _require(
        len(migrations) == 5
        and all(
            row["integrity"] == "ok"
            and row["schema_after"] == 3
            and row["original_unchanged"]
            and row["references_unchanged"]
            for row in migrations
        ),
        "Migration check failed.",
    )
    for stage in ("initial", "optimized", "final"):
        check_report(_read(f"retrieval-{stage}.json"))
    lexical = _read("lexical.json")
    _require(_hash(growth.DATA) == lexical["dataset_sha256"], "Growth data changed.")
    _require(growth.summary(lexical["cases"]) == lexical["summary"], "Lexical score mismatch.")
    check = _read("calibration-self-check.json")
    _require(
        check["synthetic_only"]
        and all(check["fixed_letter"][arm]["balanced_pct"] == 33.33 for arm in calibration.ARMS),
        "Fixed-letter control changed.",
    )
    _require(check["known_actions"]["E"]["rules_passed"] == 12, "Known-action check changed.")


def verify_scenarios(primary: Record, paired: Record, expected: Record) -> None:
    _require(primary["files"] == paired["files"] == expected, "Different model binaries.")
    _require(
        primary["temperature"] == 0
        and primary["max_tokens"] == 1
        and primary["external_calls"] == primary["cost_usd"] == 0,
        "Unexpected sampling configuration or external requests.",
    )
    _require(
        model_probe.verify(primary) == primary["summary"],
        "Recorded three-scenario decisions differ.",
    )
    _require(
        strategy_probe.verify(paired) == paired["summary"],
        "Paired strategy scores differ from recordings.",
    )


def verify_models() -> None:
    _require(
        _hash(Path(calibration.__file__))
        == "07cdaf18177e4629b443e02d135c32ad6548445cee426a782d4daaa8005abaa6",
        "Expected the original V2 scorer.",
    )
    cases = calibration.bank()
    prompts = []
    for model in MODELS:
        archive = _read(f"calibration-{model}.json")
        raw = restore(archive, cases)
        files = raw["files"]
        for path in (calibration.DATA, calibration.FILE):
            _require(_hash(path) == files[path.name], "Archived question version mismatch.")
        _require(details(raw["trials"], cases) == archive["details"], "Paired counts differ.")
        timing = _read(f"cost-{model}.json")
        _require(
            timing["trials_sha256"] == archive["trials_sha256"]
            and timing["columns"] == ["task", "input_tokens", "total_ms"]
            and summarize_cost(order(raw["trials"]), timing["calls"]) == timing["summary"],
            "Cost summary does not match this calibration.",
        )
        cost = _read(f"tokens-{model}.json")
        _require(cost["weights_sha256"] == files[f"{model}.gguf"], "Model mismatch.")
        _require(cost["server_sha256"] == files["llama-server.exe"], "Server mismatch.")
        prompts.append(verify_tokens(cost))
        primary = _read(f"models/{model}.json")
        paired = _read(f"models/{model}-strategies.json")
        expected = {k: cost[k] for k in ("server_sha256", "weights_sha256")}
        verify_scenarios(primary, paired, expected)
        print(model, archive["score"]["E-S"], archive["details"]["missed_tasks"], "missed")
        print("AGL vs raw", model_probe.compare(primary["runs"], "raw"))
        print("BM25 vs recency", paired["summary"]["all"]["changes"])
    _require(prompts[0] == prompts[1], "Models received different tokenizer inputs.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, help="Full output from python -m benchmark --full")
    args = parser.parse_args()
    verify_local(json.loads(args.public.read_bytes()) if args.public else None)
    verify_models()
    print("V0.5 archived trial, retrieval, migrations, tools, calibration and scenarios verified.")


if __name__ == "__main__":
    main()
