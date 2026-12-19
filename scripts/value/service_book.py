"""Exercise real local standards on public, historical comparisons. All people are simulated."""

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

from agent_growth import GrowthEngine, StandardBook

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.procedures import ROLES, SIDES
from scripts.value.team import Pending, elapsed, withdraw
from server.models.standard import Decision


def design(plans: Row, history: list[Row], exam: list[Row], marks: Row) -> Row:
    """Each role must independently support both directions. Do not pass any future examples."""
    check(not {row["id"] for row in history} & {row["id"] for row in exam},
          "Reused history as an exam")
    roster = {}
    for key, plan in plans.items():
        if len(plan["operations"]) != 1:
            continue
        op, = plan["operations"]
        field = op["field"]
        table = dict(zip(("lt", "gt"), SIDES if op["direction"] == "min" else SIDES[::-1],
                         strict=True))
        evidence = []
        for row in history:
            if row.get("workflow") != key or row["signs"].get(field) not in table:
                continue
            sign = row["signs"][field]
            check(table[sign] == row["winner"], "Unresolved historical counterexample")
            evidence.append({"worker": row["worker"], "sign": sign, "source": row["id"]})
        check(len(evidence) == plan["support"] >= 3, "Missing historical support")
        roles, tests = [], []
        for role in ROLES:
            samples = []
            for row in exam:
                if row.get("workflow") != key or row["role"] != role:
                    continue
                value = row["signs"].get(field)
                if value in table:
                    choice = table[value]
                    if not marks[row["id"]][choice]["exact"]:
                        samples = []
                        break
                    samples.append({"value": value, "expected": choice, "evidence": row["id"]})
            if {s["value"] for s in samples} == table.keys():
                roles.append(role)
                tests.extend(samples)
        if roles:
            tests.append({"value": None, "expected": None, "evidence": hash_value([key, "blank"])})
            roster[key] = {"field": field, "code": field + "_" + hash_value(plan)[:48],
                           "table": table, "evidence": evidence, "roles": roles, "tests": tests}
    return roster


def open_book(path: Path, key: str) -> StandardBook:
    return GrowthEngine(path).standards(agent_id="sim_transfer", domain="comparison", intent=key)


@dataclass(frozen=True)
class Active:
    key: str
    rules: Row
    book: StandardBook
    publication: Pending
    guards: dict[str, str]
    setup_us: int

    def suggest(self, task: str, role: str, signs: dict[str, str]) -> Decision:
        sign = signs.get(self.rules["field"])
        return self.book.decide(
            actor="sim_new", role=role, run_id=task, allowed_actions=list(SIDES),
            facts={self.rules["code"]: sign} if sign else {},
        )


def _check(book: StandardBook, case: str, rules: Row) -> str:
    result = book.decide(
        actor="sim_probe", run_id="probe-" + case, role=rules["roles"][0],
        facts={} if case == "absent" else {rules["code"]: "gt"},
        allowed_actions=[] if case == "denied" else list(SIDES),
        risk_level="high" if case == "high" else "medium",
    )
    check(result.action is None, "A test request unexpectedly received advice")
    return result.reason


def publish(path: Path, key: str, rules: Row, *, role_exams: bool = False) -> Active:
    start = perf_counter_ns()
    book = open_book(path, key)
    sources = []
    for row in rules["evidence"]:
        outcome = rules["table"][row["sign"]]
        sources.append(book.contribute(
            contributor="sim_" + row["worker"], field=rules["code"], value=row["sign"],
            observed=outcome, correction=outcome, event_id=row["source"], evidence=row["source"],
        ))
    draft = book.propose(event_id="draft-" + key, cognition_ids=sources, roles=rules["roles"],
                         require_role_exams=role_exams)
    exam = book.examine(draft, event_id="exam-" + key, cases=rules["tests"])
    check(exam["passed"] and exam["new_status"] == "needs_review", "Unqualified procedure")
    review = book.approve(
        draft, reviewer="sim_manager", event_id="review-" + key, exam_id=exam["exam_id"],
    )
    guards = {"before": _check(book, "before", rules)}
    book.activate(draft, review_id=review)
    reader = open_book(path, key)
    guards.update({k: _check(reader, k, rules) for k in ("high", "denied", "absent")})
    proof = Pending(draft, exam["exam_id"], review)
    return Active(key, rules, reader, proof, guards, elapsed(start))


def _inspect(book: StandardBook, revision: str) -> tuple[list[str], list[str]]:
    suggested, unknown = [], []
    token = None
    while True:
        page = book.receipts(revision, after=token, limit=8)
        for row in page.items:
            if row.run_id != "probe-absent":
                (suggested if row.action else unknown).append(row.run_id)
        token = page.next_after
        if token is None:
            return suggested, unknown


def retire(active: Active) -> Row:
    start = perf_counter_ns()
    proof = active.publication.witness()
    book = active.book
    before = _inspect(book, proof["revision"])
    book.engine.review(
        object_type="cognition", object_id=proof["sources"][0], decision="quarantine",
        reviewer="sim_manager", event_id="revoke-" + active.key,
    )
    reader = open_book(book.engine.database, active.key)
    blocked = _check(reader, "revoked", active.rules) == "unavailable"
    after = _inspect(reader, proof["revision"])
    check(before == after and blocked, "Revocation bypass or missing records")
    withdraw(book, active.publication)
    withdrawn = _check(reader, "withdrawn", active.rules) == "unavailable"
    check(withdrawn, "Still giving advice after withdrawal")
    return {**proof, "guards": active.guards, "setup_us": active.setup_us,
            "withdraw_us": elapsed(start), "rules": hash_value(active.rules),
            "blocked": blocked, "withdrawn": withdrawn, "suggested": after[0], "unknown": after[1]}
