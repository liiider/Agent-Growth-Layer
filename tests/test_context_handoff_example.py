"""Real process boundaries and conditional commits against the example order system."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from agent_growth import ConflictError, NotFoundError

from examples.context_handoff import GiftDesk
from research.context_assembly.bridge import SagHits

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("change,source", [(False, "paid"), (True, "balance")])
def test_distinct_processes_reopen_order_and_report_independent_receipt(tmp_path, change, source):
    folder = tmp_path / "case"

    def stage(name):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "examples.context_handoff", str(folder), name],
            check=True, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        return json.loads(result.stdout)

    assert stage("intake")["status"] == "sent"
    if change:
        assert stage("redeem")["status"] == "redeemed"
    review = stage("review")
    assert review["basis"] == source and review["status"] == "pending"
    assert stage("confirm")["status"] == "accepted"
    assert stage("confirm")["receipts"] == 1
    desk = GiftDesk(folder)
    assert desk.session("owner").pending("refund") == ()
    assert desk.session("owner").outcome("check").info.actor == "bo"


@pytest.mark.parametrize("edit", [
    "UPDATE orders SET grant_version=grant_version+1, enabled=0",
    "UPDATE orders SET rules=rules+1, disputed=1",
    "UPDATE orders SET version=version+1, card='redeemed'",
])
def test_host_checks_again_inside_the_write_transaction(tmp_path, edit):
    desk = GiftDesk(tmp_path / "case")
    desk.intake()
    use = desk.choose()
    with sqlite3.connect(desk.orders) as db:
        db.execute(edit)
    with pytest.raises(ConflictError):
        desk.submit(use)
    assert desk.session("owner").outcome("check").status == "pending"
    with pytest.raises(ConflictError):
        desk.confirm()


def test_changed_access_or_dispute_does_not_issue_a_working_recommendation(tmp_path):
    desk = GiftDesk(tmp_path / "case")
    desk.intake()
    with sqlite3.connect(desk.orders) as db:
        db.execute("UPDATE orders SET enabled=0, grant_version=2")
    with pytest.raises(NotFoundError):
        desk.choose()
    with sqlite3.connect(desk.orders) as db:
        db.execute("UPDATE orders SET enabled=1, grant_version=3, disputed=1, rules=2")
    with pytest.raises(ConflictError):
        desk.choose()
    with pytest.raises(FileExistsError):
        desk.intake()


def test_host_only_submits_the_recorded_decision_once(tmp_path):
    desk = GiftDesk(tmp_path / "case")
    desk.intake()
    use = desk.choose()
    with pytest.raises(ConflictError):
        desk.submit(use.model_copy(update={"run_id": "other"}))
    desk.submit(use)
    with pytest.raises(ConflictError):
        desk.submit(use)
    assert desk.confirm()["status"] == "accepted"


@pytest.mark.parametrize("changed,basis,detail", [
    (False, "paid", "支付流水号"), (True, "balance", "核销流水号"),
])
def test_local_search_only_expands_the_current_authorized_guide(
    tmp_path, changed, basis, detail, monkeypatch,
):
    directory = ROOT / "research" / "context_assembly"
    hits = SagHits.model_validate_json((directory / "hits.json").read_bytes())
    desk = GiftDesk(tmp_path / "case")
    desk.intake()
    if changed:
        desk.redeem()
    original = desk.read

    def with_guides(member, workflow, subject):
        work = original(member, workflow, subject)
        assets = []
        for asset in work.assets:
            if asset.key in {"paid", "balance"}:
                name = "unused.md" if asset.key == "paid" else "redeemed.md"
                document = (directory / "guides" / name).read_text(encoding="utf-8")
                title, body = document.strip().split("\n\n")
                asset = asset.model_copy(update={
                    "origin": name, "title": title.removeprefix("# "), "detail": body,
                })
            assets.append(asset)
        return work.model_copy(update={"assets": tuple(assets)})

    monkeypatch.setattr(desk, "read", with_guides)
    session = desk.session("bo")
    work = desk.read(session.member, "refund", "case.01")
    catalog = [a for a in work.assets if session.member.sees(a)]
    reversed_hits = hits.model_copy(update={"results": hits.results[::-1]})
    stale = hits.model_copy(update={"results": [
        h.model_copy(update={"content": "旧制度"}) for h in hits.results
    ]})
    for i, query in enumerate((None, stale, hits, reversed_hits)):
        requested = query.requested_details(catalog) if query else ()
        packet = session.pack(run_id=f"lookup.{i}", goal="复核", workflow="refund",
                              subject="case.01", details=requested)
        assert packet.status == "ready" and {"paid", "balance"} & set(packet.selected) == {basis}
        assert (detail in packet.text) == (i >= 2)
        assert "旧制度" not in packet.text
