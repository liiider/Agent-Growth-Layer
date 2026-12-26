import json
from datetime import UTC, datetime, timedelta

import pytest

from server.core.context import assemble
from server.models.context import Asset, ContextRequest, Member, Version


def member(**updates):
    return Member.model_validate({
        "workspace": "trial", "actor": "mira", "role": "support", "workflows": ["refund"],
        "tools": ["ledger"], **updates,
    })


def ask(**changes):
    return ContextRequest.model_validate({
        "run_id": "task1", "workflow": "refund", "subject": "case.1",
        "goal": "礼品卡退款应该怎么处理", "budget": 1200, **changes,
    })


NOW = datetime(2026, 2, 5, tzinfo=UTC)


def definition(key, **options):
    return {"key": key, "workflow": "refund", "roles": ["support", "quality"],
            "title": key, "kind": "knowledge", "summary": "业务资料 " + key, **options}


def entry(key, **options):
    body = Asset.model_validate(definition(key, **options))
    return Version.make("trial", "manager", body, NOW)


def basics():
    return [
        entry("rule", kind="policy", summary="按付款状态核对", requires=["payment", "basis"]),
        entry("state", kind="state", value="redeemed", subject="case.1", slot="payment",
              expires_at=NOW + timedelta(hours=1), summary="已核销"),
        entry("redeemed", slot="basis", when={"payment": "redeemed"},
              summary="查核销记录", links=["receipts"]),
        entry("purchase", slot="basis", when={"payment": "purchased"}, summary="查支付订单"),
        entry("receipts", summary="按交易号核实", links=["redeemed"]),
        entry("ledger", kind="tool", when={"payment": "redeemed"}, summary="只读流水查询"),
    ]


def build(sources=None, who=None, now=NOW, usage=None, **options):
    return assemble(who or member(), ask(**options), basics() if sources is None else sources,
                    now, usage or {})


def test_mandatory_evidence_and_links_are_separate_from_untrusted_instructions():
    data = build()
    assert data.status == "ready" and len(data.text.encode()) == data.used <= data.budget
    assert data.full >= data.used > 0 and data.issues == ()
    assert "查核销记录" in data.text and "查支付订单" not in data.text
    assert set(data.selected) == {"rule", "state", "redeemed", "receipts", "ledger"}
    assert data.tools == ("ledger",)
    lines = {line.key: line for line in data.trace}
    assert lines["receipts"].path == ("rule", "redeemed", "receipts")
    assert lines["receipts"].reason == "link" and lines["purchase"].reason == "condition"
    assert len(data.selected) == len(set(data.selected))
    assert build(list(reversed(basics()))) == data
    assert "receipts" not in build(expand=False).selected
    envelope = json.loads(data.text)
    assert envelope["goal"] == ask().goal and "按付款状态核对" in str(envelope["policies"])
    assert "查核销记录" in str(envelope["evidence"])


def test_recheck_access_before_scoring_and_do_not_expose_restricted_metadata():
    hidden = [
        entry("x_a", roles=["finance"], title="secret_a"),
        entry("x_b", subject="another", title="secret_b"),
        entry("x_c", kind="memory", owner="other", title="secret_c"),
        entry("x_d", workflow="warehouse", title="secret_d"),
    ]
    assert build(basics() + hidden) == build()
    result = build(who=member(tools=[]))
    assert not result.tools and "ledger" not in result.model_dump_json()
    assert not build(risk="high").tools
    with pytest.raises(PermissionError):
        build(who=member(workflows=["warehouse"]))


def test_expiration_ambiguity_absence_and_budget_failure_leave_no_model_text():
    source = basics()
    conflict = entry("other", kind="state", value="purchased", subject="case.1",
                     slot="payment", expires_at=NOW + timedelta(hours=1))
    for blocked in (
        build(now=NOW + timedelta(hours=1)), build(source[1:]), build([]),
        build(source[:1] + source[2:]), build([*source, conflict]),
        build(budget=64), build([*source, entry("twice", slot="basis")]),
    ):
        assert blocked.status == "blocked" and blocked.issues
        assert blocked.used == 0 and blocked.text == "" and not blocked.selected
        assert not blocked.tools
    cycle = [entry("rule", kind="policy", requires=["a"]),
             entry("a1", slot="a", requires=["b"]), entry("b1", slot="b", requires=["a"])]
    assert build(cycle).status == "blocked"


def test_optional_sources_cannot_displace_mandatory_or_be_cut_mid_sentence():
    base = [entry("required", kind="policy", summary="不得退款")]
    less = build(base)
    extra = entry("optional", title="礼品卡", summary="保留例外" * 60)
    small = build([*base, extra], budget=less.used + 25)
    assert small.text == less.text and small.full > small.used
    assert next(q for q in small.trace if q.key == "optional").reason == "budget"
    richer = build([*base, extra])
    assert extra.asset.summary in richer.text
    twin = entry("same", title="礼品卡", summary=extra.asset.summary)
    assert build([*base, extra, twin]).used == richer.used
    assert build(base, budget=less.used).status == "ready"


def test_expansion_is_capped_and_refuses_untrusted_edges():
    branches = [entry("k1", links=["k2"]), entry("k2", links=["k3"]), entry("k3")]
    active = build([entry("rule", kind="policy", links=["k1"]), *branches])
    assert "k1" in active.selected and "k2" in active.selected and "k3" not in active.selected
    with pytest.raises(ValueError):
        entry("feedback", kind="memory", links=["k1"])


@pytest.mark.parametrize("overrides", [
    {"roles": []}, {"roles": ["quality", "quality"]}, {"body": "extra"},
    {"kind": "state", "value": "seen"}, {"kind": "state", "subject": "x", "slot": "status"},
    {"expires_at": "2026-04-08"}, {"kind": "policy", "owner": "other"},
    {"kind": "tool", "value": "grant"}, {"summary": " "}, {"kind": "task"},
    {"key": "a\nother"}, {"kind": "policy", "when": {"state": "x"}},
])
def test_invalid_source_is_rejected_before_persistence(overrides):
    with pytest.raises(ValueError):
        Asset.model_validate({**definition("safe"), **overrides})


def test_structured_state_and_detail_match_exact_wire_cost_for_escaped_values():
    base = basics()
    base[2] = entry("redeemed", slot="basis", summary='单号"123"', detail="换行\n查验")
    data = build(base, details=["redeemed"])
    assert data.used == len(data.text.encode())
    body = json.loads(data.text)
    assert body["facts"]["state"]["payment"] == "redeemed"
    assert "换行" in body["evidence"]["redeemed"]
    assert "换行" not in build(base).text
    with pytest.raises(PermissionError):
        build(who=member(subjects=["case.2"]))
    assert not build(who=member(minimum_risk="high")).tools


def test_related_branch_precedes_its_higher_scoring_descendant():
    base = [entry("rule", kind="policy", links=["zz"]),
            entry("zz", links=["aa"]), entry("aa", summary="礼品卡退款注意事项")]
    assert build(base).selected == ("rule", "zz", "aa")


def test_reuse_counts_are_bounded_and_confer_no_new_authority_or_relevance():
    note = entry("late", kind="memory", summary="礼品卡注意事项")
    other = entry("other", summary="门店地址")
    base = [entry("main", kind="policy"), entry("early", summary="礼品卡办理"),
            note, other]
    out = build(base, usage={note.revision: 1, other.revision: 200})
    assert out.selected == ("main", "late", "early")
    assert build(base).selected == ("main", "early", "late")
