"""Same scope/risk rules must apply during normal search and every fallback."""

from pathlib import Path

import pytest
from agent_growth import Guidance
from fastapi.testclient import TestClient

from scripts.retrieval_baseline import SCOPE, _train
from server.config import Settings
from server.main import create_app
from server.storage.sqlite import connect

LOCAL = {"agent_id": "team", "domain": "customer_support", "intent": "refund"}


def config(path: Path, **options):
    return Settings(
        database_url=f"sqlite:///{path.resolve().as_posix()}",
        llm_provider="deterministic",
        audit_token="",
        **options,
    )


def request(client, text, scope=LOCAL, **kwargs):
    return (
        client.post("/v1/guidance", json={**scope, "context": {"message": text}, **kwargs})
        .raise_for_status()
        .json()
    )


def diagnostic(client, response):
    return (
        client.get("/v1/audit/guidance/" + response["id"])
        .raise_for_status()
        .json()["sources"]["guidance"][0]["diagnostics"]
    )


def add(client, text, scope=LOCAL, *, publish=False, risk="low", review=False):
    record = (
        client.post(
            "/v1/experiences",
            json={
                **scope,
                "user_input": "Synthetic request",
                "agent_output": "Recorded.",
                "feedback": text,
                "result_status": "corrected",
                "risk_level": risk,
            },
        )
        .raise_for_status()
        .json()
    )
    exp = client.get("/v1/experiences/" + record["experience_id"]).json()
    ref = exp["cognition_ids"][0]
    if not publish:
        return ref
    skill = (
        client.post("/v1/skills/build", json={**scope, "name": text, "cognition_ids": [ref]})
        .raise_for_status()
        .json()["skill"]
    )
    grade = (
        client.post(
            f"/v1/skills/{skill['id']}/exam",
            json={
                "evaluator": "checks",
                "cases": [{"input": "check", "actual_output": text, "expected_behavior": [text]}],
                "require_human_review": review,
            },
        )
        .raise_for_status()
        .json()
    )
    assert grade["passed"]
    return skill["id"]


def learned(result):
    return [r["id"] for r in result["rules"] if r["layer"] != "seed"]


def test_bm25_finds_old_refund_rule_and_deduplicates_without_losing_sources(tmp_path):
    path = tmp_path / "refund.db"
    settings = config(path, retrieval_strategy="bm25")
    with TestClient(create_app(settings)) as client:
        rules = _train(client, path)
        ids = {r["key"]: r["id"] for r in rules}
        for query, key in [
            ("礼品卡怎么退款？", "gift_card"),
            ("How do I get a GIFT CARD refund?", "gift_card"),
            ("余额怎么退款", "balance"),
            ("Refund my account balance", "balance"),
        ]:
            first = request(client, query, SCOPE)
            assert learned(first)[0] == ids[key]
            assert first["rules"] == request(client, query, SCOPE)["rules"]
            assert first["rules"][0]["exam_id"]
            assert first["guidance"]["seed_skills"] and first["guidance"]["tool_policy"]
            info = diagnostic(client, first)
            assert info["strategy"] == "bm25" and info["fallback"] is None
            assert query not in str(info) and info["estimated_tokens"] <= 2048
            assert "estimated_tokens" not in Guidance.from_response(first).to_prompt()
        for query in ("营业时间是几点？", "What are your opening hours?", '") OR * NOT ('):
            assert not learned(request(client, query, SCOPE))
        coupon = request(client, "优惠券", SCOPE)
        assert len(coupon["guidance"]["verified_skills"]) == 1
        assert len(coupon["guidance"]["verified_skills"][0]["evidence_refs"]) == 2
        assert diagnostic(client, coupon)["filtered"]["duplicate"] == 1


@pytest.mark.parametrize("mode", ["normal", "empty", "no_fts", "query_error", "recency"])
def test_same_eligibility_on_query_and_fallback(tmp_path, mode, monkeypatch):
    from server.storage import search_index

    settings = config(
        tmp_path / "rules.db", retrieval_strategy="recency" if mode == "recency" else "bm25"
    )
    if mode == "no_fts":
        monkeypatch.setattr(search_index, "available", lambda db: False)
    with TestClient(create_app(settings)) as client:
        target = add(client, "Verify zircon", publish=True)
        candidate = add(client, "Find zircon")
        add(client, "Review zircon", publish=True, review=True)
        add(client, "Private zircon", risk="high")
        for field in LOCAL:
            add(client, "Other zircon", {**LOCAL, field: "other"}, publish=True)
        withdrawn = add(client, "Blocked zircon", publish=True)
        client.patch(
            f"/v1/skills/{withdrawn}/status", json={"status": "quarantined"}
        ).raise_for_status()
        if mode == "query_error":
            import sqlite3

            def broken(*args, **kwargs):
                raise sqlite3.OperationalError("raw input must not leak")

            monkeypatch.setattr(search_index, "search", broken)
        text = None if mode == "empty" else "zircon"
        ordinary = request(client, text)
        assert learned(ordinary) == [target, candidate]
        assert learned(request(client, text, risk_level="high")) == [target]
        assert diagnostic(client, ordinary)["fallback"] == {
            "empty": "empty_context",
            "query_error": "query_failed",
            "no_fts": "fts_unavailable",
        }.get(mode)
        assert "raw input" not in str(diagnostic(client, ordinary))
        source = client.get(f"/v1/skills/{target}").json()["evidence_refs"][0]
        client.patch(
            f"/v1/cognitions/{source}/status", json={"status": "quarantined"}
        ).raise_for_status()
        assert learned(request(client, text)) == [candidate]


def test_index_rebuild_revision_and_repeated_backfill(tmp_path):
    from server.storage.sqlite import rebuild_index

    settings = config(tmp_path / "index.db", retrieval_strategy="bm25")
    with TestClient(create_app(settings)) as client:
        key = add(client, "Read zircon", publish=True)
        assert learned(request(client, "zircon")) == [key]
        for _ in range(2):
            stats = rebuild_index(settings.database_url)
            assert stats["indexed"] == 2 and stats["ready"]
        client.patch(
            f"/v1/skills/{key}", json={"name": "Changed", "procedure": ["opal"], "constraints": []}
        ).raise_for_status()
        assert learned(request(client, "zircon")) == []
        client.post(
            f"/v1/skills/{key}/exam",
            json={
                "evaluator": "checks",
                "cases": [
                    {"input": "Check", "actual_output": "opal", "expected_behavior": ["opal"]}
                ],
            },
        ).raise_for_status()
        assert learned(request(client, "zircon")) == []
        assert learned(request(client, "opal")) == [key]
        with connect(settings.database_url) as db:
            db.execute("UPDATE search_state SET ready=0")
        assert diagnostic(client, request(client, "unmatched"))["fallback"] == "index_not_ready"
        rebuild_index(settings.database_url)
        assert learned(request(client, "unmatched")) == []


def test_budget_preserves_mandatory_text_and_skips_whole_optional_rules(tmp_path):
    settings = config(tmp_path / "budget.db", retrieval_strategy="bm25", prompt_budget=8)
    with TestClient(create_app(settings)) as client:
        before = request(client, "zircon")
        add(client, "Never refund zircon without a receipt", publish=True)
        after = request(client, "zircon")
        info = diagnostic(client, after)
        assert before["guidance"] == after["guidance"]
        assert info["mandatory_over_budget"]
        assert (
            info["estimated_tokens"]
            == (len(Guidance.from_response(after).to_prompt().encode()) + 2) // 3
        )
    with TestClient(
        create_app(settings.model_copy(update={"prompt_budget": info["estimated_tokens"] + 1}))
    ) as client:
        result = request(client, "zircon")
        assert not learned(result)
        assert diagnostic(client, result)["filtered"]["budget"] == 1


def test_weight_and_negation_survive_candidates(tmp_path):
    settings = config(tmp_path / "rules.db", retrieval_strategy="bm25")
    with TestClient(create_app(settings)) as client:
        keys = {
            add(client, "Allow zircon only for members"),
            add(client, "Do not allow zircon for guests"),
        }
        assert set(learned(request(client, "zircon"))) == keys
        imported = (
            client.post(
                "/v1/skills/import_prompt", json={**LOCAL, "prompt": "Handle zircon separately."}
            )
            .raise_for_status()
            .json()["skill"]
        )
        response = request(client, "zircon")
        assert imported["id"] in learned(response)
        assert "unverified" in Guidance.from_response(response).to_prompt()
        assert not learned(request(client, "zircon", risk_level="high"))


def test_candidate_heading_does_not_duplicate_or_truncate_a_condition(tmp_path):
    correction = "Check the zircon warranty before refunding, unless the purchase was a gift."
    with TestClient(create_app(config(tmp_path / "once.db"))) as client:
        add(client, correction)
        response = request(client, "zircon")
        prompt = Guidance.from_response(response).to_prompt()
        assert prompt.count(correction) == 1
        assert prompt.count("Check the zircon warranty") == 1
        assert "Constraints:\n- " + correction in prompt
