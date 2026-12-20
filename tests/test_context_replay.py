"""Check replay accounting without exposing labels to either worker."""

from datetime import UTC, datetime, timedelta

import pytest

from research.handoff import shop
from scripts.verify_context import score, worker


def test_replay_cannot_pass_by_abstaining_or_reusing_old_results():
    rows = score({1: {}, 2: {}}, {})
    assert rows["passed"] is False and rows["correct"] == 0
    assert rows["total"] == 50 and rows["pairs"] == 25
    assert rows["changed"] + rows["unchanged"] == rows["pairs"]


def test_missing_or_unfounded_stale_rejections_are_counted():
    outputs = {epoch: {} for epoch in (1, 2)}
    for order in shop.orders():
        for epoch in outputs:
            expected = shop.expected(order, epoch)
            blocked = expected["tool"] == "hold"
            outputs[epoch][order["id"]] = {
                "decision": None if blocked else expected,
                "status": "blocked" if blocked else "accepted",
            }
    good = {q["id"]: shop.expected(q, 1) != shop.expected(q, 2) for q in shop.orders()}
    passed = score(outputs, good)
    assert passed["passed"] is True
    assert set(passed["by_role"]) == {"受理员", "复核员"}
    assert sum(entry["correct"] for entry in passed["by_role"].values()) == 50
    all_blocked = score(outputs, dict.fromkeys(good, True))
    assert not all_blocked["passed"] and all_blocked["false_blocks"] == 16
    none_blocked = score(outputs, dict.fromkeys(good, False))
    assert not none_blocked["passed"] and none_blocked["missed_blocks"] == 9
    no_check = score(outputs, {})
    assert not no_check["passed"] and no_check["missing_checks"] == 25


def test_worker_and_queue_are_separate_and_need_no_expected_answers(tmp_path, monkeypatch):
    # Cover both roles and the single paused policy. Do not give the workers test labels.
    rows = [next(q for q in shop.orders() if q["role"] == "受理员"),
            next(q for q in shop.orders() if q["role"] == "复核员")]
    paused = next(q for q in shop.orders() if shop.expected(q, 2)["tool"] == "hold")
    if paused not in rows:
        rows.append(paused)
    monkeypatch.setattr(shop, "orders", lambda: rows)
    monkeypatch.setattr(shop, "expected", lambda *_: pytest.fail("Worker read labels."))
    (tmp_path / "expiry.txt").write_text((datetime.now(UTC) + timedelta(hours=1)).isoformat())
    worker(tmp_path, "send", 2)
    worker(tmp_path, "receive", 2)
    with pytest.raises(FileNotFoundError):
        worker(tmp_path, "confirm", 2)
    worker(tmp_path, "settle", 2)
    results = worker(tmp_path, "confirm", 2)
    assert results[paused["id"]] == {"decision": None, "status": "blocked"}
    assert sum(r["status"] == "accepted" for r in results.values()) == len(rows) - 1
    assert worker(tmp_path, "confirm", 2) == results
