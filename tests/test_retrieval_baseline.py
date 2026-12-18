import json
from pathlib import Path

import pytest


def test_twelve_refund_rules_expose_a_recency_cutoff(tmp_path):
    from scripts.retrieval_baseline import run, summarize

    destination = tmp_path / "refund"
    report = run(destination, repeats=2)
    assert json.loads((destination / "report.json").read_text(encoding="utf-8")) == report
    assert report["policy"] == "scoped-recency-v2"
    rules = report["rules_oldest_first"]
    assert len(rules) == 12 and rules[0]["key"] == "gift_card"
    assert len({r["id"] for r in rules}) == 12
    assert all(r["exam_id"] and r["version"] for r in rules)
    rows = {row["case"]: row for row in report["rows"]}
    # The current time policy takes the same ten IDs, then groups identical instructions.
    expected_order = [r["id"] for r in reversed(rules[-10:]) if r["key"] != "coupon"]
    for row in rows.values():
        assert row["verified"] == expected_order
        assert len(row["latency_ms"]) == 2 and min(row["latency_ms"]) >= 0
        assert row["prompt_bytes"] > row["prompt_chars"] > 0
        assert row["required_seed_retained"]
        assert row["tool_policy_retained"]
    assert rows["gift_zh"]["verified"] == rows["balance_zh"]["verified"]
    assert rows["gift_zh"]["target"] not in expected_order
    assert rows["gift_en"]["target"] == rows["gift_zh"]["target"]
    assert rows["balance_zh"]["target"] == expected_order[0]
    assert rows["unrelated"]["target"] is None
    assert rows["unrelated"]["verified"]
    assert rows["duplicate"]["duplicate_instructions"] == 0
    assert rows["gift_zh"]["candidates"] and not rows["high_risk"]["candidates"]
    assert summarize(report["rows"]) == report["summary"]
    with pytest.raises(FileExistsError):
        run(destination, repeats=1)


def test_archive_reproduces_the_miss_without_claiming_agent_behavior():
    from scripts.retrieval_baseline import summarize

    directory = Path("docs/testing/retrieval")
    legacy, current = [
        json.loads((directory / name).read_text(encoding="utf-8"))
        for name in ("original.json", "scoped-recency.json")
    ]
    assert legacy["rules_oldest_first"] == current["rules_oldest_first"]
    for report in (legacy, current):
        assert summarize(report["rows"]) == report["summary"]
        assert report["summary"]["gift_card_rank"] is None
        assert report["summary"]["balance_rank"] == 1
        assert report["summary"]["no_target_false_selections"] > 0
        assert report["model_runs"] == "not_run"
        assert report["external_calls"] == 0
    assert legacy["summary"]["high_risk_candidates"] > 0
    assert current["policy"] == "scoped-recency-v1"
    duplicate = next(row for row in current["rows"] if row["case"] == "duplicate")
    assert duplicate["duplicate_instructions"] == 1
    assert current["summary"]["high_risk_candidates"] == 0
