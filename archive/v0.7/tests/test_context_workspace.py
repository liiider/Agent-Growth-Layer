from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from agent_growth import ConflictError, GrowthEngine, NotFoundError


def bind(engine, actor="ana", role="support", **options):
    return engine.context(**{
        "workspace": "north", "actor": actor, "role": role, "workflows": ["refund"], **options,
    })


def source(key="rule", kind="policy", **changes):
    return {"workflow": "refund", "key": key, "title": key, "kind": kind, "summary": "核对原单",
            "roles": ["support", "quality", "manager"], **changes}


def request(run="run.01", **overrides):
    return {"run_id": run, "workflow": "refund", "subject": "case.01",
            "goal": "我的专属提示 退款要核实什么", **overrides}


@pytest.fixture
def team(tmp_path):
    engine = GrowthEngine(tmp_path / "context.db")
    manager = bind(engine, "kai", "manager", manage=True)
    manager.publish(source())
    return engine, manager, bind(engine), bind(engine, "bo", "quality", attest=True)


def test_publish_permissions_and_scoping(team):
    engine, owner, worker, quality = team
    with pytest.raises(PermissionError):
        worker.publish(source("other"))
    with pytest.raises(PermissionError):
        owner.publish(source("other", workflow="finance"))
    with pytest.raises(PermissionError):
        worker.publish(source("personal", "memory", owner="bo", roles=["support"]))
    with pytest.raises(PermissionError):
        worker.publish(source("personal", "memory", owner="ana", roles=["support", "quality"]))
    with pytest.raises(PermissionError):
        owner.publish(source("note", "memory", owner="ana"))
    owner.publish(source("extra", "knowledge", links=["secret"]))
    owner.publish(source("secret", "knowledge", roles=["manager"]))
    worker.publish(source("mine", "memory", owner="ana", roles=["support"], summary="核对原价"))
    assert {v.asset.key for v in owner.catalog()} == {"rule", "extra", "secret"}
    assert {v.asset.key for v in quality.catalog()} == {"rule", "extra"}
    assert "secret" not in str(worker.catalog())
    assert len(worker.catalog()) == 3
    mine, = [v for v in worker.catalog() if v.asset.key == "mine"]
    assert "mine" in worker.pack(**request("private", goal="核对")).selected
    assert not owner.affected(mine.revision)
    assert bind(engine, workspace="south").catalog() == ()
    assert bind(engine, "zoe").pack(**request()).status == "ready"
    assert [r.run_id for r in worker.runs()] == ["private"]


def test_revision_race_stale_resolution_and_audit(team):
    engine, owner, worker, quality = team
    old, = worker.catalog()
    data = worker.pack(**request())
    assert bind(engine).resolve("run.01") == worker.pack(**request()) == data
    with pytest.raises(ConflictError):
        worker.pack(**request(goal="changed"))
    with pytest.raises(NotFoundError):
        quality.resolve("run.01")
    with pytest.raises(NotFoundError):
        owner.resolve("run.01")
    with pytest.raises(NotFoundError):
        bind(engine, subjects=[]).resolve("run.01")
    with pytest.raises(ConflictError):
        owner.publish(source())
    with pytest.raises(PermissionError):
        worker.withdraw("rule", old.revision, "changed")

    def change(i):
        try:
            return owner.publish(source(summary=f"新规则{i}"), expected_revision=old.revision)
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        winner, = [v for v in pool.map(change, (1, 2)) if v]
    assert winner.previous == old.revision
    assert [r.run_id for r in owner.affected(old.revision)] == ["run.01"]
    assert old.asset.summary not in str(owner.affected(old.revision))
    with pytest.raises(PermissionError):
        quality.affected(old.revision)
    with pytest.raises(ConflictError):
        worker.resolve("run.01")
    with pytest.raises(ConflictError):
        worker.pack(**request())
    assert winner.asset.summary in worker.pack(**request("run.02")).text
    with pytest.raises(ConflictError):
        owner.withdraw("rule", old.revision, "changed")
    retired = owner.withdraw("rule", winner.revision, "取代")
    assert retired.previous == winner.revision and retired.withdrawn == "取代"
    assert not worker.catalog()
    newer = worker.pack(**request("run.03"))
    assert newer.status == "blocked" and newer.text == ""
    assert "我的专属提示" not in str(owner.runs())
    assert [v.revision for v in owner.history("rule")] == [
        retired.revision, winner.revision, old.revision,
    ]
    assert owner.history("rule")[0].reason == "取代"
    assert winner.asset.summary not in str(owner.history("rule"))
    with pytest.raises(ConflictError):
        owner.publish(source("rule", "memory"), expected_revision=retired.revision)
    owner.publish(source(), expected_revision=retired.revision)
    with pytest.raises(ConflictError):
        worker.resolve("run.02")


def test_expired_and_new_required_material_invalidate_previous_runs(team, monkeypatch):
    _, owner, worker, _ = team
    clock = datetime(2026, 5, 19, tzinfo=UTC)
    monkeypatch.setattr("agent_growth.context._now", lambda: clock)
    original = worker.pack(**request())
    assert original.status == "ready"
    owner.publish(source("ticket", "task", subject="case.01",
                         expires_at=clock + timedelta(hours=1)))
    with pytest.raises(ConflictError):
        worker.resolve("run.01")
    assert worker.pack(**request("run.02")).status == "ready"
    clock += timedelta(hours=2)
    with pytest.raises(ConflictError):
        worker.resolve("run.02")
    assert worker.pack(**request("run.03")).status == "blocked"


def test_named_handoff_rebuilds_in_new_role_without_carrying_sender_text(team):
    engine, owner, worker, quality = team
    worker.publish(source("mine", "memory", owner="ana", roles=["support"],
                          summary="退款私有备注"))
    owner.publish(source("review", "task", roles=["quality", "manager"],
                         subject="case.01", summary="核对质检流水"))
    data = worker.pack(**request(risk="high"))
    assert "私有备注" in data.text and "质检" not in data.text
    transfer = dict(transfer_id="ticket1", run_id="run.01", recipient="bo",
                    role="quality", purpose="review")
    ticket = worker.send(**transfer)
    assert ticket == worker.send(**transfer)
    assert quality.inbox() == (ticket,)
    assert "我的专属提示" not in str(ticket) and "私有" not in str(ticket)
    for stranger in (worker, owner, bind(engine, "bo"), bind(engine, "jo", "quality"),
                     bind(engine, "bo", "quality", subjects=[]),
                     bind(engine, "bo", "quality", workspace="south")):
        assert not stranger.inbox()
        with pytest.raises(NotFoundError):
            stranger.accept("ticket1", run_id="abc", goal="接手核查")
    rule, = [v for v in owner.catalog() if v.asset.key == "rule"]
    owner.publish(source(summary="新版本流程"), expected_revision=rule.revision)
    accepted = quality.accept("ticket1", run_id="abc", goal="接手核查")
    assert accepted == quality.accept("ticket1", run_id="abc", goal="接手核查")
    assert not quality.inbox()
    assert "质检流水" in accepted.text and "新版本流程" in accepted.text
    assert "私有备注" not in str(accepted) and "我的专属提示" not in str(accepted)
    assert quality.runs()[0].transfer_id == ticket.transfer_id
    assert quality.runs()[0].risk == "high"
    with pytest.raises(ConflictError):
        quality.accept("ticket1", run_id="new", goal="接手核查")
    with pytest.raises(ConflictError):
        worker.send(**{**transfer, "transfer_id": "late"})


def test_invalid_handoff_and_newly_blocked_acceptance(team):
    _, owner, worker, quality = team
    rule, = owner.catalog()
    worker.pack(**request())
    with pytest.raises(ValueError):
        worker.send(run_id="run.01", transfer_id="bad", recipient="bo", role="quality",
                    purpose="copy private content")
    worker.send(run_id="run.01", transfer_id="safe", recipient="bo", role="quality",
                purpose="review")
    owner.withdraw("rule", rule.revision, "撤回")
    blocked = quality.accept("safe", run_id="new", goal="接手核查")
    assert blocked.status == "blocked"
    assert len(quality.inbox()) == 1
    with pytest.raises(ConflictError):
        quality.send(run_id="new", transfer_id="again", recipient="ana", role="support",
                     purpose="continue")
