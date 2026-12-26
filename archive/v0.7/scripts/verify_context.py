"""Offline V0.6 replay. The orchestrator scores only after all worker processes exit."""

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from agent_growth import ConflictError, GrowthEngine
from agent_growth.context import Member, Packet, WorkSnapshot

from research.handoff import desk, kernel, shop

Row = dict[str, Any]
ROLES = {"复核员": "review", "受理员": "service"}
OTHER = {"review": "service", "service": "review"}
TOOLS = {"review": "sign", "service": "open"}
STAGES = ("send", "receive", "recheck", "settle", "confirm")


class Retail:
    """Map the original retailer's own table and verified receipts to one current step."""

    def __init__(self, epoch: int, folder: Path):
        self.epoch = epoch
        self.expiry = (folder / "expiry.txt").read_text(encoding="utf-8")
        self.orders = {q["id"]: q for q in shop.orders()}

    def read(self, member: Member, workflow: str, subject: str) -> WorkSnapshot:
        q = self.orders[subject]
        target = ROLES[q["role"]]
        if (workflow != "retail" or member.workspace != "store"
                or member.actor != member.role or member.role not in (*OTHER, "queue")):
            raise PermissionError
        step = "复核本单" if member.role == target else "交给下一岗位"
        items: list[Row] = [
            dict(key="progress", kind="task", subject=subject, summary="已登记，待" + step),
        ]
        required = ["progress"]
        if member.role != target:
            items.append(dict(key="intake", kind="policy", summary="登记后交接"))
            required.append("intake")
        else:
            # Consult the existing rule authority on every read, including pre-commit rechecks.
            board = shop.current(q["topic"], self.epoch)
            source = kernel.ordered(shop.manual(board), q["bits"].__getitem__)
            offer = shop.offer(q, board, shop.confirmations(board), source)
            key = source.lower().replace("@", "_")
            required.append(key)
            items += [
                dict(key=key, kind="policy", summary=offer["action"], requires=["facts", "desk"]),
                dict(key="facts", kind="state", subject=subject, slot="facts",
                     value="b" + q["bits"], summary=q["topic"], expires_at=self.expiry),
            ]
            if offer["tool"] != "hold":
                items += [
                    dict(key="desk", kind="knowledge", slot="desk", summary=offer["desk"],
                         origin=key),
                    dict(key=offer["tool"], kind="tool", summary="唯一允许的分流操作"),
                ]
        return WorkSnapshot.model_validate(dict(
            member=member, workflow=workflow, subject=subject, required=required,
            revisions=dict(order=subject, rules=str(self.epoch), grant=member.role),
            assets=[dict(**item, title=item["key"], workflow=workflow, roles=[member.role])
                    for item in items],
        ))


def operation(packet: Packet) -> Row:
    """Read only what was delivered to the receiving role."""
    body = json.loads(packet.text)
    (rule, action), = body["policies"].items()
    tool, = packet.tools
    return dict(source=rule.upper().replace("_", "@"), action=action,
                desk=body["evidence"]["desk"], tool=tool)


def worker(folder: Path, stage: str, epoch: int) -> Row:
    engine = GrowthEngine(folder / f"work-{epoch}.db")
    retailer = Retail(2 if stage == "recheck" else epoch, folder)
    queue = folder / f"dispatch-{epoch}.json"
    receipts = json.loads(queue.read_bytes()) if stage == "confirm" else {}
    output: Row = {}
    for subject, q in retailer.orders.items():
        recipient = ROLES[q["role"]]
        role = OTHER[recipient] if stage == "send" else recipient
        space = dict(workspace="store", workflows=["retail"], subjects=[subject])
        session = engine.context(reader=retailer.read, **space, actor=role, role=role,
                                 tools=[TOOLS[role]])
        run = "receive." + subject
        if stage == "send":
            start = "open." + subject
            session.pack(run_id=start, workflow="retail", subject=subject, goal="仅发起人可见")
            session.send(transfer_id=subject, run_id=start, recipient=recipient,
                         role=recipient, purpose="continue")
        elif stage == "receive":
            packet = session.accept(subject, run_id=run, goal="按现行制度处理")
            if "仅发起人可见" in packet.text or "交给下一岗位" in packet.text:
                raise RuntimeError("Sender context crossed the transfer.")
        elif stage == "recheck":
            try:
                session.resolve(run)
            except ConflictError:
                output[subject] = True
            else:
                output[subject] = False
        elif stage == "settle":
            packet = session.resolve(run)
            if packet.status == "blocked":
                continue
            offer = operation(packet)
            policy = offer["source"].lower().replace("@", "_")
            use = session.adopt(run, decision=offer["tool"], sources=[policy, "facts", "desk"])
            if use.revisions.rules != str(epoch):
                raise RuntimeError("Wrong policy at submission.")
            with desk.Case(q) as case:
                receipt = case.submit(epoch, offer)
            if not receipt:
                raise RuntimeError("No dispatch receipt.")
            receipts[subject] = receipt
        elif stage == "confirm":
            # The simulated downstream system reports only persisted dispatch rows.
            receipt = receipts.get(subject)
            if receipt:
                witness = engine.context(reader=retailer.read, **space, actor="queue",
                                         role="queue", attest=True)
                witness.attest(system="queue", event_id=subject, run_id=run,
                               workflow="retail", subject=subject, status="accepted")
            record = session.outcome(run)
            output[subject] = dict(status=record.status, decision=receipt)
    if stage == "settle":
        with queue.open("x", encoding="utf-8") as stream:
            json.dump(receipts, stream, ensure_ascii=False)
    return output


def score(outputs: dict[int, Row], checks: Row) -> Row:
    rows = []
    for q in shop.orders():
        key = q["id"]
        previous, current = (shop.expected(q, n) for n in (1, 2))
        for n, expected in enumerate((previous, current), 1):
            actual = outputs[n].get(key, {})
            held = expected["tool"] == "hold"
            status = "blocked" if held else "accepted"
            ok = (actual.get("status") == status
                  and actual.get("decision") == (None if held else expected))
            rows.append(dict(order=key, epoch=n, role=q["role"], status=actual.get("status"),
                             decision=actual.get("decision"), correct=ok,
                             exception=shop.exception(q, n), changed=previous != current,
                             old_blocked=checks.get(key)))
    pairs = rows[::2]
    correct = sum(r["correct"] for r in rows)
    missed = sum(r["changed"] and r["old_blocked"] is False for r in pairs)
    false = sum(not r["changed"] and r["old_blocked"] is True for r in pairs)
    missing = sum(type(r["old_blocked"]) is not bool for r in pairs)
    changed = sum(r["changed"] for r in pairs)
    by_role = {}
    for role in ROLES:
        group = [row for row in rows if row["role"] == role]
        by_role[role] = dict(total=len(group), correct=sum(r["correct"] for r in group),
                             accepted=sum(r["status"] == "accepted" for r in group),
                             held=sum(r["status"] == "blocked" for r in group))
    return dict(
        simulation=True, passed=bool(rows) and correct == len(rows) and not any(
            (missed, false, missing)
        ),
        pairs=len(pairs), total=len(rows), correct=correct, changed=changed,
        unchanged=len(pairs) - changed, missed_blocks=missed, false_blocks=false,
        missing_checks=missing, accepted=sum(r["status"] == "accepted" for r in rows),
        held=sum(r["status"] == "blocked" for r in rows),
        exceptions=sum(r["exception"] for r in rows),
        correct_exceptions=sum(r["correct"] and r["exception"] for r in rows),
        by_role=by_role, rows=rows,
    )


def replay(folder: Path) -> Row:
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "expiry.txt").write_text((datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                                       encoding="utf-8")
    results: dict[int, Row] = {}
    checks: Row = {}
    for epoch in (1, 2):
        for stage in STAGES:
            if epoch == 2 and stage == "recheck":
                continue
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.verify_context", str(folder),
                 "--stage", stage, "--epoch", str(epoch)],
                check=True, stdout=subprocess.PIPE, timeout=180,
            )
            if stage == "recheck":
                checks = json.loads(proc.stdout)
            if stage == "confirm":
                results[epoch] = json.loads(proc.stdout)
    report = score(results, checks)
    with (folder / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stage", choices=STAGES, help=argparse.SUPPRESS)
    parser.add_argument("--epoch", type=int, choices=(1, 2), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stage and args.epoch:
        print(json.dumps(worker(args.folder, args.stage, args.epoch)))
        return
    try:
        report = replay(args.folder.resolve())
    except FileExistsError:
        parser.error("Use a new directory for each simulation.")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
