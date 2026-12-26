"""Replay a fictional gift-card handoff against the existing AGL SDK."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from agent_growth import ConflictError, GrowthEngine

from research.context_assembly.bridge import SagHits

HERE = Path(__file__).parent
SCOPE = {"workspace": "store", "workflows": ["refund"], "subjects": ["case.01"]}
CASE = {"subject": "case.01", "workflow": "refund"}
REVIEW = ["manager", "quality"]
SHARED = [*REVIEW, "support"]


@pytest.mark.parametrize("raw", [
    '{"protocol_version":1,"results":[]}',
    '{"protocol_version":2,"results":[{"path":"./rogue.md","content":123}]}',
])
def test_reject_invalid_response(raw: str) -> None:
    with pytest.raises(ValueError):
        _ = SagHits.model_validate_json(raw)


@pytest.mark.parametrize("status,expected,excluded", [
    ("redeemed", "冲正记录", "购卡支付记录"),
    ("unused", "原支付渠道", "余额账本"),
])
def test_handoff(tmp_path: Path, status: str, expected: str, excluded: str) -> None:
    db = tmp_path / "local.db"
    engine = GrowthEngine(db)
    owner = engine.context(**SCOPE, actor="kai", role="manager", manage=True)
    agent = engine.context(**SCOPE, actor="ana", role="support")

    # Local stand-ins for the process owner and a current read from the order system.
    policy = owner.publish(dict(workflow="refund", key="rule", kind="policy", roles=SHARED,
                                title="退款", summary="仅核对，禁止直接退款。", requires=["card"]))
    record = owner.publish(dict(**CASE, key="record", kind="state", roles=SHARED, title="核销状态",
                                summary="本单记录", slot="card", value="unused",
                                expires_at=datetime.now(UTC) + timedelta(minutes=5)))
    _ = owner.publish(dict(**CASE, key="check", kind="task", roles=REVIEW, title="复核",
                           summary="复核退款凭据。", requires=["guide"]))
    for key, summary in [
        ("redeemed", "已核销查余额账本，争议暂停并转人工。"),
        ("unused", "未核销查购卡支付记录，支付未确认则暂停。"),
    ]:
        guide = HERE / "guides" / f"{key}.md"
        title, body = guide.read_text(encoding="utf-8").strip().split("\n\n")
        _ = owner.publish(dict(workflow="refund", key=key, kind="knowledge", roles=REVIEW,
                               slot="guide", when={"card": key}, origin=guide.name,
                               title=title.removeprefix("# "), summary=summary, detail=body))

    _ = agent.publish(dict(workflow="refund", key="mine", kind="memory", roles=["support"],
                           owner="ana", title="退款", summary="客服私有备注"))
    first = agent.pack(**CASE, run_id="intake", goal="退款登记")
    assert "客服私有备注" in first.text and set(first.selected) == {"rule", "record", "mine"}
    assert '"card":"unused"' in first.text
    ticket = agent.send(transfer_id="handoff", run_id="intake", recipient="bo",
                        role="quality", purpose="review")
    assert "私有备注" not in str(ticket) and "退款登记" not in str(ticket)

    # Same intake in both cases. Only one order changes while the handoff is pending.
    if status != record.asset.value:
        new_state = record.asset.model_copy(update={"value": status})
        _ = owner.publish(new_state, expected_revision=record.revision)
        with pytest.raises(ConflictError):
            _ = agent.resolve("intake")
    else:
        assert agent.resolve("intake") == first

    # A fresh session, an independently issued grant, no input from the sender's prompt.
    review = GrowthEngine(db).context(**SCOPE, actor="bo", role="quality")
    brief = review.pack(**CASE, run_id="brief", goal="复核凭据")
    assert status in brief.selected and expected not in brief.text
    source = Path(os.environ.get("AGL_SAG_HITS", HERE / "hits.json"))
    hits = SagHits.model_validate_json(source.read_text(encoding="utf-8-sig"))
    assert not hits.requested_details(agent.catalog())
    details = hits.requested_details(review.catalog())
    assert set(details) == {"unused", "redeemed"}
    packet = review.accept("handoff", run_id="review", goal="复核凭据", details=details)
    assert packet.status == "ready" and status in packet.selected and expected in packet.text
    assert all(s not in packet.text for s in (excluded, "私有备注", "退款登记"))
    assert review.resolve("review") == packet

    for change in ({"path": "../other.md"}, {"content": "旧版，直接退款"}):
        altered = SagHits(protocol_version=2, results=[
            row.model_copy(update=change) for row in hits.results
        ])
        assert not altered.requested_details(review.catalog())

    _ = owner.withdraw("rule", policy.revision, "制度暂停")
    with pytest.raises(ConflictError):
        _ = review.resolve("review")
    retry = review.pack(**CASE, run_id="retry", goal="复核凭据", details=details)
    assert retry.status == "blocked" and retry.text == ""
    affected = {item.run_id for item in owner.affected(policy.revision)}
    assert affected == {"intake", "brief", "review"}
