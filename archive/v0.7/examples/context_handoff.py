"""One fictional gift-card case. Run intake, [redeem], review and confirm separately."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agent_growth import ConflictError, GrowthEngine, NotFoundError
from agent_growth.context import Adoption, ContextWorkspace, Member, WorkSnapshot

CASE = {"workflow": "refund", "subject": "case.01"}
ROLES = {"ana": "service", "bo": "review", "owner": "manager", "queue": "witness"}


class GiftDesk:
    """The demo host binds trusted identities. AGL never writes the order database."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.orders = folder / "orders.db"

    def session(self, actor: str) -> ContextWorkspace:
        return GrowthEngine(self.folder / "context.db").context(
            workspace="shop", actor=actor, role=ROLES[actor], reader=self.read,
            workflows=["refund"], subjects=["case.01"], manage=actor == "owner",
            attest=actor == "queue",
        )

    def intake(self) -> dict[str, str]:
        self.folder.mkdir(parents=True, exist_ok=False)
        until = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        with closing(sqlite3.connect(self.orders)) as db, db:
            db.execute("""CREATE TABLE orders (
                id TEXT PRIMARY KEY, card TEXT, version INTEGER, rules INTEGER, disputed INTEGER,
                grant_version INTEGER, enabled INTEGER, valid_until TEXT, receipt_run TEXT)""")
            db.execute("INSERT INTO orders VALUES (?, 'unused', 1, 1, 0, 1, 1, ?, NULL)",
                       (CASE["subject"], until))
        agent = self.session("ana")
        agent.pack(**CASE, run_id="start", goal="登记来件")
        agent.send(transfer_id="handoff", run_id="start", recipient="bo",
                   role="review", purpose="review")
        return {"status": "sent"}

    def redeem(self) -> dict[str, str]:
        with closing(sqlite3.connect(self.orders)) as db, db:
            changed = db.execute(
                """UPDATE orders SET card='redeemed', version=version+1
                   WHERE id=? AND card='unused' AND receipt_run IS NULL""", (CASE["subject"],),
            )
            if not changed.rowcount:
                raise ConflictError("Order cannot be redeemed.")
        return {"status": "redeemed"}

    def read(self, who: Member, workflow: str, subject: str) -> WorkSnapshot:
        if (who.workspace != "shop" or ROLES.get(who.actor) != who.role
                or (workflow, subject) != ("refund", CASE["subject"])):
            raise PermissionError
        with closing(sqlite3.connect(self.orders)) as db:
            db.row_factory = sqlite3.Row
            order = db.execute("SELECT * FROM orders WHERE id=? AND (enabled=1 OR ?=0)",
                               (subject, who.role == "review")).fetchone()
        if order is None:
            raise PermissionError

        def source(key: str, kind: str, summary: str, **other: object) -> dict[str, object]:
            return dict(key=key, kind=kind, summary=summary, title=key, workflow=workflow,
                        roles=list(ROLES.values()), **other)

        review = who.role == "review"
        work = "复核凭据" if review else "转复核岗"
        assets = [
            source("policy", "policy", "只核验凭据，不退款。", requires=["card"]),
            source("step", "task", "已受理，未退款，待" + work, subject=subject,
                   requires=["basis"] if review else []),
            source("state", "state", "订单系统核销状态", slot="card", value=order["card"],
                   subject=subject, expires_at=order["valid_until"]),
        ]
        if review:
            assets += [
                source("paid", "knowledge", "查购卡支付记录与原支付渠道。",
                       slot="basis", when={"card": "unused"}, origin="payments.1"),
                source("balance", "knowledge", "查余额账本与冲正记录。",
                       slot="basis", when={"card": "redeemed"}, origin="ledger.1"),
            ]
        if order["disputed"]:
            assets.append(source("hold", "policy", "争议转人工。", requires=["clearance"]))
        return WorkSnapshot.model_validate(dict(
            member=who, workflow=workflow, subject=subject, required=["policy", "step"],
            revisions=dict(order=str(order["version"]), rules=str(order["rules"]),
                           grant=str(order["grant_version"])),
            assets=assets,
        ))

    def choose(self) -> Adoption:
        review = self.session("bo")
        packet = review.accept("handoff", run_id="check", goal="核对退款凭据")
        if packet.status != "ready":
            raise ConflictError("Return this case to manual review.")
        basis, = {"paid", "balance"}.intersection(packet.selected)
        return review.adopt("check", decision=basis, sources=["state", basis])

    def submit(self, use: Adoption) -> None:
        # This check belongs inside the host's write, even after a successful adopt().
        if (use.workspace, use.workflow, use.subject, use.actor, use.role) != (
            "shop", "refund", CASE["subject"], "bo", "review"
        ):
            raise PermissionError
        try:
            recorded = self.session("bo").outcome(use.run_id)
        except NotFoundError:
            raise ConflictError("Decision unavailable.") from None
        if recorded.adoption != use or recorded.status != "pending":
            raise ConflictError("Decision changed or already confirmed.")
        version = use.revisions
        with closing(sqlite3.connect(self.orders)) as db, db:
            updated = db.execute(
                """UPDATE orders SET receipt_run=?
                   WHERE id=? AND version=? AND rules=? AND grant_version=?
                   AND enabled=1 AND disputed=0 AND valid_until>? AND receipt_run IS NULL
                   AND ((card='unused' AND ?='paid') OR (card='redeemed' AND ?='balance'))""",
                (use.run_id, use.subject, version.order, version.rules, version.grant,
                 datetime.now(UTC).isoformat(), use.decision, use.decision),
            )
            if not updated.rowcount:
                raise ConflictError("Order changed or already assigned.")

    def review(self) -> dict[str, str]:
        choice = self.choose()
        self.submit(choice)
        return {"status": self.session("bo").outcome(choice.run_id).status,
                "basis": choice.decision}

    def confirm(self) -> dict[str, object]:
        with closing(sqlite3.connect(self.orders)) as db:
            row = db.execute("SELECT receipt_run FROM orders WHERE id=?", (CASE["subject"],))
            run_id, = row.fetchone()
        if not run_id:
            raise ConflictError("No queue receipt.")
        result = self.session("queue").attest(
            **CASE, system="queue", event_id="ack.01", run_id=run_id, status="accepted",
        )
        return {"status": result.status, "receipts": len(result.events)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("step", choices=["intake", "redeem", "review", "confirm"])
    args = parser.parse_args()
    desk = GiftDesk(args.folder)
    if args.step != "intake" and not desk.orders.is_file():
        parser.error("Start with intake in a new folder.")
    actions = {"intake": desk.intake, "redeem": desk.redeem, "review": desk.review,
               "confirm": desk.confirm}
    try:
        print(json.dumps(actions[args.step]()))
    except (ConflictError, NotFoundError, OSError, sqlite3.Error, ValueError):
        parser.error("Step unavailable. Check the trial folder, current grants and order state.")


if __name__ == "__main__":
    main()
