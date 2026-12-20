"""The same work changes while a different person is picking it up."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from sqlite3 import connect
from types import SimpleNamespace

import pytest
from agent_growth import ConflictError, GrowthEngine, NotFoundError
from agent_growth.context import WorkSnapshot

CASE = {"workflow": "refund", "subject": "order.7"}
REQUEST = {**CASE, "run_id": "open", "goal": "复核凭据"}
ADDRESS = dict(transfer_id="move", recipient="bo", role="review", purpose="review", run_id="open")
CLAIM = dict(run_id="review", decision="route", sources=["paid", "card"])
ACCEPT = dict(system="inbox", event_id="e1", status="accepted", run_id="review", **CASE)


def item(key, kind="knowledge", **changes):
    return dict({"key": key, "kind": kind, "title": key, "summary": key,
                 "roles": ["service", "review", "owner"], "workflow": "refund"}, **changes)


@pytest.fixture
def work(tmp_path):
    engine = GrowthEngine(tmp_path / "work.db")
    expiry = datetime.now(UTC) + timedelta(hours=1)
    src = SimpleNamespace(
        rows=[
            item("rule", "policy", requires=["state", "basis"], summary="不得退款"),
            item("progress", "task", subject="order.7", summary="已受理，未退款，待复核"),
            item("card", "state", subject="order.7", slot="state", value="unused",
                 expires_at=expiry),
            item("paid", slot="basis", when={"state": "unused"}, summary="查支付记录",
                 detail="支付渠道", origin="payments.v1"),
            item("balance", slot="basis", when={"state": "used"}, summary="查余额账本"),
            item("note", "memory", summary="复核凭据 私人提醒"),
            item("irrelevant", summary="复核凭据 未经请求的内容"),
            item("ledger", "tool"),
        ],
        required=["progress", "rule"], originals=[], denied=set(), forbidden=set(),
        revisions=dict(order="v1", rules="r1", grant="a1"), reads=[], tools=["ledger"],
    )

    def load(member, workflow, subject):
        src.reads.append((member.actor, subject))
        if member.actor in src.denied:
            raise PermissionError("upstream private description")
        return WorkSnapshot.model_validate(dict(
            member={**member.model_dump(), "tools": src.tools},
            workflow=workflow, subject=subject, revisions=src.revisions,
            required=src.required, originals=src.originals,
            assets=[r for r in src.rows if r["key"] not in src.forbidden],
        ))

    def bind(actor="ana", role="service", **grant):
        return engine.context(**{
            "workspace": "store", "actor": actor, "role": role, "workflows": ["refund"],
            "subjects": ["order.7"], "reader": load, **grant,
        })

    src.bind = bind
    src.service = bind()
    src.review = bind("bo", "review", tools=["ledger"])
    src.owner = bind("kai", "owner", manage=True)
    src.bank = bind("queue", "owner", attest=True)
    return src


def handed(work):
    packet = work.service.pack(**REQUEST)
    assert packet.status == "ready" and "已受理" in packet.text
    return work.service.send(**ADDRESS)


def reviewed(work):
    handed(work)
    return work.review.accept("move", run_id="review", goal="复核凭据")


def test_live_scope_is_reloaded_and_old_grants_are_only_a_ceiling(work):
    assert not work.service.pack(**REQUEST).tools
    assert handed(work).recipient == "bo"
    assert work.review.inbox()
    work.denied.add("bo")
    assert not work.review.inbox()
    with pytest.raises(NotFoundError, match="unavailable"):
        work.review.accept("move", run_id="stolen", goal="复核")
    work.denied.clear()
    work.rows[2]["value"] = "used"
    packet = work.review.accept("move", run_id="review", goal="复核凭据")
    assert packet.tools == ("ledger",)
    assert "查余额账本" in packet.text and "查支付记录" not in packet.text
    assert "私人" not in packet.text and "未经请求" not in packet.text
    with pytest.raises(ConflictError):
        work.service.resolve("open")
    work.tools = []
    with pytest.raises(ConflictError):
        work.review.resolve("review")
    work.denied.add("bo")
    assert work.review.runs() == ()
    with pytest.raises(NotFoundError):
        work.review.adopt(**CLAIM)


def test_live_operations_cannot_be_resumed_through_the_local_path(work):
    handed(work)
    local = work.bind("bo", "review", reader=None)
    assert not local.inbox()
    with pytest.raises(NotFoundError):
        local.accept("move", run_id="new", goal="read")
    with pytest.raises(NotFoundError):
        work.bind(reader=None).resolve("open")
    with pytest.raises(PermissionError):
        work.bind(subjects=[]).pack(**REQUEST)
    with pytest.raises(NotFoundError):
        work.bind("bo", "service").accept("move", run_id="bad", goal="x")


@pytest.mark.parametrize("failure", ["denied", "root", "missing", "conflict", "expired",
                                     "budget", "original", "withdrawn"])
def test_cannot_lose_a_requirement_or_publish_a_private_reason(work, failure):
    if failure == "denied":
        work.rows[3]["roles"] = ["owner"]
        work.rows[3]["title"] = "受限文件"
    elif failure == "root":
        work.required.append("secret")
        work.rows.append(item("secret", "policy", roles=["owner"], title="受限文件"))
    elif failure == "missing":
        work.forbidden.add("progress")
    elif failure == "conflict":
        work.rows.append(item("other", slot="basis"))
    elif failure == "expired":
        work.rows[2]["expires_at"] = datetime.now(UTC) - timedelta(minutes=1)
    elif failure == "original":
        work.originals = ["paid"]
        work.rows[3].pop("detail")
    elif failure == "withdrawn":
        work.forbidden.add("rule")
    result = work.service.pack(**REQUEST, budget=64 if failure == "budget" else 2000)
    assert result.status == "blocked" and result.issues and not result.tools
    assert result.text == "" and not result.selected and result.used == 0
    assert "受限文件" not in str(result) and "secret" not in str(result)
    with pytest.raises(ConflictError):
        work.service.send(**ADDRESS)


def test_expansion_uses_only_current_material_and_does_not_displace_requirements(work):
    brief = work.service.pack(**REQUEST)
    assert "支付渠道" not in brief.text
    full = work.service.pack(**{**REQUEST, "run_id": "full"}, details=["balance", "paid"])
    assert "支付渠道" in full.text and "查余额账本" not in full.text
    assert work.service.pack(**{**REQUEST, "run_id": "tight"}, details=["paid"],
                             budget=brief.used).text == brief.text
    work.originals = ["paid"]
    assert work.service.pack(**{**REQUEST, "run_id": "must"},
                             budget=brief.used).status == "blocked"


def test_added_exception_invalidates_old_recommendation_and_keeps_an_impact_list(work):
    packet = reviewed(work)
    source = next(t.revision for t in packet.trace if t.key == "paid")
    assert {r.run_id for r in work.owner.affected(source)} == {"open", "review"}
    work.rows.append(item("hold", "policy", requires=["manual"]))
    work.revisions["rules"] = "r2"
    with pytest.raises(ConflictError):
        work.review.adopt(**CLAIM)
    assert work.review.pack(**{**REQUEST, "run_id": "new"}).status == "blocked"
    assert "review" in {s.run_id for s in work.owner.pending("refund")}
    with pytest.raises(PermissionError):
        work.review.pending("refund")


def test_adoption_results_and_reversal_are_distinct_scoped_and_idempotent(work):
    packet = reviewed(work)
    assert work.owner.outcome("review").status == "issued"
    with pytest.raises(ConflictError):
        work.bank.attest(**ACCEPT)
    with pytest.raises(ConflictError):
        work.review.adopt(**{**CLAIM, "sources": ["balance"]})
    adoption = work.review.adopt(**CLAIM)
    assert adoption == work.review.adopt(**CLAIM)
    assert set(adoption.references) == {"paid", "card"} < set(packet.selected)
    assert adoption.revisions.order == "v1" and adoption.expires_at
    assert work.owner.outcome("review").status == "pending"
    with pytest.raises(ConflictError):
        work.review.adopt(**{**CLAIM, "decision": "wrong"})
    with pytest.raises(PermissionError):
        work.bind("bo", "review", attest=True).attest(**ACCEPT)
    with pytest.raises(PermissionError):
        work.service.attest(**ACCEPT)
    with pytest.raises(NotFoundError):
        work.service.outcome("review")
    with pytest.raises(NotFoundError):
        work.bank.attest(**{**ACCEPT, "subject": "other"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: work.bank.attest(**ACCEPT), range(2)))
    assert results[0] == results[1]
    work.rows[3]["origin"] = "payments.v2"
    done = work.owner.outcome("review")
    assert done.status == "accepted" and done.adoption == adoption and len(done.events) == 1
    assert "review" not in {s.run_id for s in work.owner.pending("refund")}
    with pytest.raises(ConflictError):
        work.bank.attest(**{**ACCEPT, "status": "returned"})
    correction = {**ACCEPT, "status": "reversed", "event_id": "e2", "reverses": "e1",
                  "proposal": "request.12"}
    with pytest.raises(ConflictError):
        work.bank.attest(**{**correction, "system": "unrelated"})
    work.bank.attest(**correction)
    work.bank.attest(**correction)
    pending = work.owner.review_queue("refund")
    assert len(pending) == 1 and pending[0].status == "reversed"
    assert pending[0].events[-1].proposal == "request.12"
    with pytest.raises(PermissionError):
        work.review.review_queue("refund")
    work.bank.attest(**{**ACCEPT, "event_id": "e3"})
    assert work.owner.outcome("review").status == "accepted"
    assert not work.owner.review_queue("refund")
    assert not work.owner.pending("refund")


def test_recheck_refreshes_policy_fence_only_if_effective_context_is_unchanged(work):
    first = reviewed(work)
    work.revisions["rules"] = "r2"
    assert work.review.resolve("review") == first
    assert work.review.adopt(**CLAIM).revisions.rules == "r2"
    work.rows[3]["origin"] = "payments.revised"
    with pytest.raises(ConflictError):
        work.review.resolve("review")


def test_live_inputs_never_fall_back_to_the_local_catalog(work):
    local = work.bind("kai", "owner", reader=None, manage=True)
    local.publish(item("local_only", "policy"))
    assert "local_only" not in reviewed(work).text
    with pytest.raises(PermissionError):
        work.service.catalog()
    with pytest.raises(PermissionError):
        work.owner.publish(item("x", "policy"))
    with pytest.raises(PermissionError):
        work.service.history("local_only")
    with pytest.raises(PermissionError):
        work.owner.withdraw("local_only", local.catalog()[0].revision, "retire")

    def outage(member, workflow, subject):
        raise TimeoutError("内部私有路径")

    with pytest.raises(ConflictError, match="unavailable"):
        work.bind("bo", "review", reader=outage).resolve("review")


def test_returned_and_disputed_receipts_never_become_rules(work):
    reviewed(work)
    work.review.adopt(**CLAIM)
    returned = dict(ACCEPT, event_id="bad", status="returned", proposal="fix.1")
    assert work.bank.attest(**returned).status == "returned"
    assert work.bank.attest(**ACCEPT).status == "disputed"
    assert len(work.owner.review_queue("refund")) == 1
    assert work.review.resolve("review").status == "ready"
    with pytest.raises(ValueError):
        work.bank.attest(**dict(ACCEPT, reverses="bad"))
    with pytest.raises(ValueError):
        work.bank.attest(**dict(ACCEPT, proposal="wrong"))


def test_wrong_snapshot_and_expired_permissions_fail_closed(work):
    reader = work.service._reader

    def mixed(member, workflow, subject):
        return reader(member, workflow, subject).model_copy(update={"subject": "order.8"})

    with pytest.raises(NotFoundError):
        work.bind(reader=mixed).pack(**REQUEST)
    reviewed(work)
    work.revisions["grant"] = "a2"
    with pytest.raises(ConflictError):
        work.review.adopt(**CLAIM)


def test_bad_reader_and_new_risk_cannot_reuse_a_previous_run(work):
    with pytest.raises(ConflictError, match="unavailable"):
        work.bind(reader=lambda *_: None).pack(**REQUEST)
    handed(work)
    with pytest.raises(ConflictError):
        work.bind(minimum_risk="high").resolve("open")


def test_retried_transfer_closes_earlier_blocked_attempt_only_in_pending_list(work):
    handed(work)
    work.forbidden.add("paid")
    assert work.review.accept("move", run_id="retry", goal="check").status == "blocked"
    assert work.review.inbox()
    work.forbidden.clear()
    assert work.review.accept("move", run_id="review", goal="check").status == "ready"
    assert {r.run_id for r in work.owner.pending("refund")} == {"review"}
    assert work.owner.outcome("retry").status == "blocked"
    work.review.adopt(**CLAIM)
    work.bank.attest(**ACCEPT)
    assert not work.owner.pending("refund")


def test_mandatory_original_has_priority_over_optional_expansion(work):
    work.rows += [item("appendix", summary="brief", detail="required details")]
    work.originals = ["appendix"]
    brief = work.service.pack(**REQUEST)
    assert "required details" in brief.text
    tight = work.service.pack(**dict(REQUEST, run_id="new"), details=["paid"],
                              budget=brief.used)
    assert tight.text == brief.text


def test_host_material_stays_out_of_the_local_catalog_and_run_record(work, tmp_path):
    reviewed(work)
    work.review.adopt(**CLAIM)
    work.bank.attest(**ACCEPT)
    with closing(connect(tmp_path / "work.db")) as db:
        assert not db.execute("SELECT 1 FROM ctx_sources").fetchone()
        ledger = "\n".join(db.iterdump())
    for private in ("已受理", "查支付记录", "支付渠道", "payments.v1", "私人提醒"):
        assert private not in ledger


def test_forwarding_a_case_cannot_hide_a_late_return_from_the_owner(work):
    reviewed(work)
    work.review.adopt(**CLAIM)
    work.bank.attest(**ACCEPT)
    work.review.send(run_id="review", transfer_id="again", recipient="ana",
                     role="service", purpose="continue")
    work.service.accept("again", run_id="later", goal="follow up")
    work.bank.attest(**dict(ACCEPT, event_id="cancel", status="reversed", reverses="e1"))
    work.bank.attest(**dict(ACCEPT, event_id="reject", status="returned", proposal="fix.2"))
    issue, = work.owner.review_queue("refund")
    assert issue.info.run_id == "review" and issue.status == "returned"
    assert issue.events[-1].proposal == "fix.2"
    work.denied.add("kai")
    assert work.owner.review_queue("refund") == ()


def test_local_records_keep_the_previous_wire_format_and_reopen(work, tmp_path):
    local = work.bind("kai", "owner", reader=None, manage=True)
    local.publish(item("local_policy", "policy"))
    packet = local.pack(**REQUEST)
    local.send(**ADDRESS)
    with closing(connect(tmp_path / "work.db")) as db:
        rows = db.execute("SELECT info, record FROM ctx_runs").fetchone()
        ticket, = db.execute("SELECT record FROM ctx_transfers").fetchone()
    assert all('"live":' not in row and '"revisions":' not in row for row in (*rows, ticket))
    assert work.bind("kai", "owner", reader=None).resolve("open") == packet
