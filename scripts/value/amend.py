"""Replace one confirmation at a time and isolate the effect on matched historical tasks."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from agent_growth import GrowthEngine
from agent_growth.confirmations import Shortlist

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.ranking import Entry, Fit, learn

ARMS = ("visible", "n5", "n20", "n50", "all", "alternate", "blind50", "uniform")
Marks = dict[int, int]


@dataclass(frozen=True)
class Support:
    visible: int
    alternate: int
    missing: int | None
    uniform: int


def supports(past: list[Entry], field: str) -> dict[int, Support]:
    results = {}
    for i, item in enumerate(past):
        shown = set(item.pool.order[field][:5])
        known = item.gold.intersection(item.pool.ids)
        order = sorted(known, key=lambda j: hash_value(["one", i, j]))
        visible = [v for v in order if v in shown]
        if visible:
            missing = next((v for v in order if v not in shown), None)
            results[i] = Support(visible[0], visible[min(1, len(visible) - 1)], missing, order[0])
    return results


def assignments(known: dict[int, Support]) -> tuple[dict[str, Marks], dict[str, int]]:
    original = {i: v.visible for i, v in known.items()}
    offers = sorted((i for i, v in known.items() if v.missing is not None),
                    key=lambda i: hash_value(["offer", i]))
    random = sorted(known, key=lambda i: hash_value(["check", i]))[:50]
    groups = {"visible": original, "uniform": {i: v.uniform for i, v in known.items()}}
    for name, indices in (("n5", offers[:5]), ("n20", offers[:20]), ("n50", offers[:50]),
                          ("all", offers), ("blind50", random), ("alternate", offers[:20])):
        proposal = dict(original)
        for i in indices:
            value = known[i].alternate if name == "alternate" else known[i].missing
            if value is not None:
                proposal[i] = value
        groups[name] = proposal
    changed = {k: sum(v != original[i] for i, v in group.items()) for k, group in groups.items()}
    return groups, changed


def reviewed(
    engine: GrowthEngine, name: str, held: int, start: str, field: str,
    past: list[Entry], supplements: Marks, *, dependencies: list[Row] | None = None,
) -> tuple[Marks, list[Row], Callable[[], int]]:
    """Only fabricated host, contributor and independent reviewer identities."""
    scope = {"agent_id": "sim_sources", "domain": name, "intent": f"{start}-{held}"}
    inbox = engine.confirmations(**scope)
    owner = GrowthEngine(engine.database).confirmations(**scope)
    verified: Marks = {}
    approvals = []
    receipts: list[tuple[Shortlist, str]] = []
    for i, doc in supplements.items():
        row = past[i]
        role = f"sim_role_{row.fold % 2}"
        actor = f"sim_worker_{row.fold}"
        batch = inbox.record(
            run_id=f"history-{i}", actor=actor, role=role,
            revision=hash_value([name, start, field, held]),
            candidates=[str(v) for v in row.pool.ids],
            shown=[str(v) for v in row.pool.order[field][:5]],
        )
        report = inbox.confirm(batch, actor=actor, source=str(doc), evidence=f"proof-{i}")
        permission = list(batch.candidates)
        check(report.missed and not owner.approved(batch, authorized=permission),
              "Unapproved evidence was released")
        approval = owner.approve(batch, report, reviewer="sim_owner", event_id=f"approve-{i}")
        blocked = not inbox.approved(batch, authorized=list(batch.shown))
        evidence, = inbox.approved(batch, authorized=permission)
        check(blocked and evidence.review_id == approval, "Unauthorized label or stale approval")
        if dependencies is not None:
            dependencies.append({"receipt": batch, "label": evidence, "authorized": permission})
        verified[i] = int(evidence.source)
        approvals.append({"fingerprint": batch.fingerprint, "review": approval,
                          "event": report.cognition_id, "blocked": blocked,
                          "missed": evidence.missed})
        receipts.append((batch, report.cognition_id))

    def retract() -> int:
        for batch, cognition in receipts:
            engine.review(object_type="cognition", object_id=cognition, reviewer="sim_owner",
                          decision="quarantine", event_id="stop-" + batch.run_id)
            check(not inbox.approved(batch, authorized=list(batch.candidates)),
                  "Withdrawn evidence remained in the export")
        return len(receipts)
    return verified, approvals, retract


def fit_cell(
    data: list[Entry], name: str, start: str, plans: list[Row], *,
    fit: Fit = learn, engine: GrowthEngine | None = None,
) -> Row:
    positions: list[Row] = [{} for _ in data]
    log = []
    for held in range(FOLDS):
        _, other, _, _ = crossfit(held)
        history = [r for r in data if r.fold in other]
        indices = [i for i, r in enumerate(data) if r.fold == held]
        field = "raw" if start == "raw" else plans[held]["fixed"]
        known = supports(history, field)
        groups, changed = assignments(known)
        proofs = []
        retire = None
        if engine is not None:
            edits = {i: key for i, key in groups["n20"].items() if key != known[i].visible}
            verified, proofs, retire = reviewed(engine, name, held, start, field, history, edits)
            check(verified == edits, "Incomplete reviewed set")
            groups["n20"] = {**groups["visible"], **verified}
        for arm, group in groups.items():
            training = [replace(history[i], gold=frozenset((key,))) for i, key in group.items()]
            orders, _ = fit(training, [data[i].pool for i in indices])
            for idx, ids in zip(indices, orders, strict=True):
                check(len(ids) == len(set(ids)) <= 10 and set(ids) <= set(data[idx].pool.ids),
                      "Different candidates")
                positions[idx][arm] = [j for j, doc in enumerate(ids, 1) if doc in data[idx].gold]
        retired = retire() if retire is not None else 0
        log.append({"count": len(known), "checks": min(50, len(known)),
                    "changed": changed, "proofs": proofs, "retired": retired})
        if engine is not None:
            print(name, start, held, "done", retired, flush=True)
    return {"log": log, "positions": positions}


def measure(
    records: list[Row], start: str, plans: list[Row], bundle: Row, *, require_proof: bool = True,
) -> Row:
    check(len(bundle["log"]) == FOLDS, "Missing folds")
    rows = []
    for old, new in zip(records, bundle["positions"], strict=True):
        check(set(new) == set(ARMS), "Missing comparison")
        fixed = plans[old["fold"]]["fixed"]
        rows.append({**old, "positions": {**new, "reference": old["positions"][fixed]}})
    events = set()
    for i, audit in enumerate(bundle["log"]):
        _, team, _, _ = crossfit(i)
        key = "raw" if start == "raw" else plans[i]["fixed"]
        present = [[n for n in r["positions"][key] if n <= 5] for r in records if r["fold"] in team]
        eligible = sum(bool(v) for v in present)
        missing = sum(0 < len(v) < r["available"] for v, r in zip(
            present, [r for r in records if r["fold"] in team], strict=True))
        delta = audit["changed"]
        check(audit["count"] == eligible and audit["checks"] == min(50, eligible)
              and delta["visible"] == 0 and delta["all"] == missing
              and all(delta[f"n{n}"] == min(n, missing) for n in (5, 20, 50))
              and 0 <= delta["alternate"] <= delta["n20"]
              and 0 <= delta["blind50"] <= delta["n50"]
              and 0 <= delta["uniform"] <= missing, "Invalid matched history")
        if require_proof:
            check(audit["retired"] == len(audit["proofs"]) == delta["n20"], "Missing review")
            for proof in audit["proofs"]:
                check(proof["missed"] is True and proof["blocked"] is True
                      and len(proof["fingerprint"]) == 64 and proof["review"]
                      and proof["event"] not in events, "Bad proof")
                events.add(proof["event"])
    arms = {k: score_rows(rows, k) for k in (*ARMS, "reference")}
    chosen, ref = arms["n20"], arms["visible"]
    signal = (chosen["all5"] + 1e-12 >= ref["all5"] + 0.03 and chosen["recall5"] >= ref["recall5"]
              and chosen["all5"] > arms["alternate"]["all5"])
    return {
        "arms": arms, "signal": signal, "tasks": sum(r["count"] for r in bundle["log"]),
        "approvals": len(events), "checks": sum(r["checks"] for r in bundle["log"]),
        "changes": {key: sum(r["changed"][key] for r in bundle["log"]) for key in ARMS},
    }
