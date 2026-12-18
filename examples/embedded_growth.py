"""Run an offline fixture in a new database. No server, hooks or real reviewer required."""

import argparse
import json
from pathlib import Path
from typing import Any

from agent_growth import GrowthEngine

SCOPE = {"agent_id": "demo", "domain": "software_engineering", "intent": "code_change"}
CORRECTION = "Include the test command and exit code in the delivery note."


def example(database: Path) -> dict[str, Any]:
    if database.exists():
        raise FileExistsError("Choose a new database path for this isolated example.")
    engine = GrowthEngine(database)
    task = dict(**SCOPE, task_id="first-change", run_id="a")
    guide = engine.guide(**task)
    if "Code Change Checklist" not in guide.to_prompt():
        raise RuntimeError("Missing the packaged coding seed.")
    record = engine.learn(
        **task,
        guidance_id=guide.id,
        injected_rules=[],
        user_input="Summarize a test run.",
        agent_output="Done.",
        result_status="corrected",
        feedback=CORRECTION,
        metadata={"fixture": True},
    )
    skill = engine.build_skill(
        **SCOPE, event_id="draft", name="Report tests", cognition_ids=record["cognition_ids"]
    )
    exam = engine.run_exam(
        skill["id"],
        event_id="score",
        evaluator="manual_score",
        skill_version=skill["version"],
        reviewer="example-fixture",
        rationale="The sample reports the command and nonzero exit code.",
        score=1.0,
        cases=[
            {
                "input": "Summarize the failing run.",
                "actual_output": "python -m pytest exited 1. One assertion failed.",
                "expected_behavior": ["python -m pytest", "exited 1"],
            }
        ],
        require_human_review=True,
    )
    if not exam["passed"] or exam["new_status"] != "needs_review":
        raise RuntimeError("The sample must be awaiting review.")
    review = engine.review(
        event_id="approve",
        object_type="skill",
        object_id=skill["id"],
        decision="approve",
        reviewer="example-fixture",
        skill_version=skill["version"],
        exam_id=exam["exam_id"],
    )
    restarted = GrowthEngine(database)
    again = dict(**SCOPE, task_id="second-change", run_id="b")
    next_guide = restarted.guide(**again)
    if CORRECTION not in next_guide.to_prompt() or review["new_status"] != "verified":
        raise RuntimeError("Expected the reviewed version after reopening the file.")
    # There is no host in this demo. Do not claim injection or execution for task B.
    report = restarted.evaluate(**SCOPE, groups={"before": ["a"], "after": ["b"]})
    return {
        "fixture": True,
        "skill_id": skill["id"],
        "version": skill["version"],
        "exam_id": exam["exam_id"],
        "review_id": review["review_id"],
        "reused": next_guide.rules[0]["id"] == skill["id"],
        **report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    print(json.dumps(example(parser.parse_args().database), indent=2))


if __name__ == "__main__":
    main()
