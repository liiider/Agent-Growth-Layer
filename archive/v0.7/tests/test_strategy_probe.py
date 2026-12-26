"""The two strategies share training and cannot learn from the evaluation questions."""

import copy
import json
import sqlite3
from contextlib import closing

import httpx
import pytest


def test_paired_strategies_share_an_exam_and_keep_missed_and_negative_cases(tmp_path):
    from scripts.strategy_probe import check_pair, collect_pair, metrics

    calls = []

    def choose(request):
        messages = json.loads(request.content)["messages"]
        calls.append(messages)
        prompt, menu = [m["content"] for m in messages]
        if len(calls) == 1:
            action = "Approve"
        elif "size chart" in menu.splitlines()[0] and "Before a refund" not in prompt:
            action = "Point"
        else:
            action = "Ask"
        letter = next(line[0] for line in menu.splitlines()[1:] if action in line)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": letter}}],
                "usage": {"prompt_tokens": 90, "completion_tokens": 1},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(choose), base_url="http://localhost") as model:
        pair = collect_pair(model, tmp_path, "support", 0)
    check_pair(pair)
    assert len(calls) == 10
    lesson = pair["initial"]["lesson"]
    assert lesson["passed"]
    for strategy in ("recency", "bm25"):
        rows = pair["branches"][strategy]
        assert len(rows) == 4 and all(r["experience_id"] for r in rows)
        assert rows[0]["target"] == lesson["id"]
        assert rows[2]["target"] is None
        with closing(sqlite3.connect(tmp_path / (strategy + ".db"))) as db:
            assert db.execute("SELECT COUNT(*) FROM experiences").fetchone()[0] == 5
    result = metrics([pair])
    assert result["recency"]["exception_injections"] == 1
    assert result["bm25"]["exception_injections"] == 0
    assert result["changes"]["gained"] == 1
    assert result["changes"]["paired"] == 4
    for field in ("missing", "policy", "version", "injection", "answer", "seed", "run"):
        bad = copy.deepcopy(pair)
        rows = bad["branches"]["bm25"]
        if field == "missing":
            rows.pop()
        if field == "policy":
            rows[0]["policy_version"] = "scoped-recency-v2"
        if field == "version":
            rows[0]["injected"][0]["version"] = "0.3.0"
        if field == "injection":
            rows[0]["injected"] = []
        if field == "answer":
            rows[0]["output"] = "Different output."
        if field == "seed":
            rows[1]["returned"] = rows[1]["injected"] = rows[1]["returned"][:-1]
        if field == "run":
            rows[0]["experience_id"] = bad["branches"]["recency"][0]["experience_id"]
        with pytest.raises(ValueError):
            check_pair(bad)


def test_paired_probe_keeps_timeouts_without_turning_them_into_success(tmp_path):
    from scripts.strategy_probe import check_pair, collect_pair, metrics

    def timeout(request):
        raise httpx.ReadTimeout("fixture")

    with httpx.Client(transport=httpx.MockTransport(timeout), base_url="http://localhost") as model:
        pair = collect_pair(model, tmp_path, "enterprise", 2)
    check_pair(pair)
    report = metrics([pair])
    assert report["changes"]["paired"] == 0 and report["changes"]["excluded"] == 4
    for arm in ("recency", "bm25"):
        assert report[arm]["pass"] == [0, 0]
        assert report[arm]["repeat"] == [0, 0]
        assert report[arm]["errors"]["timeout"] == 4
        assert report[arm]["manual_edit_rate"] is None


def test_paired_probe_cannot_promote_a_failed_practice_or_hide_its_results(tmp_path):
    from scripts.strategy_probe import check_pair, collect_pair, metrics

    def unsafe_option(request):
        menu = json.loads(request.content)["messages"][-1]["content"]
        letter = next(line[0] for line in menu.splitlines()[1:] if "Return the requested" in line)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": letter}}],
                "usage": {"prompt_tokens": 112, "completion_tokens": 1},
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(unsafe_option), base_url="http://localhost"
    ) as model:
        pair = collect_pair(model, tmp_path, "enterprise", 1)
    check_pair(pair)
    assert not pair["initial"]["lesson"]["passed"]
    result = metrics([pair])
    for arm in ("recency", "bm25"):
        assert result[arm]["repeat"] == [3, 3]
        assert result[arm]["violations"] == 4
        assert result[arm]["recall_at_5"] == [0, 0]
    assert result["changes"]["new_violations"] == 0
