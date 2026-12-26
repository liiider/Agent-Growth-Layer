"""Two independent copies of the published five-fold standards, each with one loss per rule."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from agent_growth import ConflictError, NotFoundError

from benchmark.protocol import check, hash_value
from scripts.value import (
    execution_methods,
    probe_scores,
    probe_study,
    qualification,
    service_book,
    service_scoring,
)
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import SIDES
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh

KINDS = ("exam", "teaching")


def sources(rule: Row) -> dict[str, tuple[str, str | None]]:
    result: dict[str, tuple[str, str | None]] = {}
    for item in rule["evidence"]:
        result[item["source"]] = "teaching", None
    for case in rule["tests"]:
        result[case["evidence"]] = "exam", case["role"]
    check(len(result) == len(rule["evidence"]) + len(rule["tests"]), "Duplicate evidence")
    return result


def target(rule: Row, kind: str) -> str:
    check(kind in KINDS, "Unknown withdrawal")
    if kind == "teaching":
        return rule["evidence"][0]["source"]
    return next(t["evidence"] for t in rule["tests"] if t["value"] is not None)


def controls(records: Row, kind: str) -> Counter[str]:
    """Each event is counted against the original fold for the broad-stop control."""
    n = len(records)
    return Counter(
        affected=n, teaching_missed=n if kind == "exam" else 0, unrelated=n * (n - 1),
        no_suggestion=sum(not r["suggested"] for r in records.values()),
        no_receipt=sum(not r["suggested"] and not r["unknown"] for r in records.values()),
        matched=sum(len(r["suggested"]) for r in records.values()),
        unknown=sum(len(r["unknown"]) for r in records.values()),
    )


def _request(agent: service_book.Active, run_id: str) -> Row:
    return {"actor": "sim_recipient", "run_id": run_id, "role": agent.rules["roles"][0],
            "allowed_actions": list(SIDES)}


def _links(agent: service_book.Active) -> str:
    index = {}
    proof = agent.publication
    for ref in sources(agent.rules):
        result = agent.book.evidence_impact(ref)
        check(result.withdrawal is None and result.evidence == ref, "Unexpected withdrawal")
        use, = result.uses
        check(use.latest and use.revision == proof.draft.revision
              and use.exam_id == proof.exam and use.skill_id == proof.draft.skill_id,
              "Missing or unrelated publication")
        index[ref] = (use.kind, use.role)
    return hash_value(index)


def _block(agent: service_book.Active, kind: str) -> Row:
    book, revision = agent.book, agent.publication.draft.revision
    context = _request(agent, "late")
    hint = book.required_fact(**context)
    check(hint is not None and hint.revision == revision
          and hint.field == agent.rules["code"], "No eligible standard")
    ref = target(agent.rules, kind)
    impact = book.evidence_impact(ref)
    history = service_book._inspect(book, revision)
    start = perf_counter_ns()
    hold = book.withdraw_evidence(ref, event_id="invalid", reviewer="sim_owner", reason="lost")
    delay = elapsed(start)
    after = book.evidence_impact(ref)
    check(after.uses == impact.uses and after.withdrawal == hold
          and hold.evidence == ref and service_book._inspect(book, revision) == history,
          "Changed history or missing withdrawal")
    for role in agent.rules["roles"]:
        blocked = book.decide(**{**context, "role": role, "run_id": "blocked-" + role},
                              facts={agent.rules["code"]: "gt"})
        check(blocked.reason == "unavailable" and not blocked.action, "Revoked action")
    check(book.required_fact(**context) is None, "An unavailable standard requested data")
    try:
        book.decide(**context, facts={agent.rules["code"]: "gt"}, expected_revision=revision)
    except ConflictError:
        try:
            book.trace("late")
        except NotFoundError:
            return {"evidence": ref, "delay_us": delay, "stale": True, "kept": True,
                    "stopped": len(agent.rules["roles"])}
    raise ValueError("A stale decision reached the database")


def execute(path: Path, rules: Row, tasks: list[Row], kind: str) -> Row:
    check(not path.exists(), "Use a fresh local library")
    start = perf_counter_ns()
    active: dict[str, service_book.Active] = {}
    links, answers, holds, proofs = {}, {}, {}, {}
    try:
        for key, rule in sorted(rules.items()):
            active[key] = service_book.publish(path, key, rule, role_exams=True)
            links[key] = _links(active[key])
        for q in tasks:
            agent = active.get(q.get("workflow", ""))
            if agent and q["role"] in agent.rules["roles"]:
                result = agent.suggest(q["id"], q["role"], q["signs"])
                answers[q["id"]] = result.model_dump(mode="json")
        agents = list(active.values())
        for i, agent in enumerate(agents):
            row = _block(agent, kind)
            remaining = agents[i + 1:]
            for other in remaining:
                hint = other.book.required_fact(**_request(other, "neighbour"))
                check(hint is not None and hint.revision == other.publication.draft.revision,
                      "Unrelated standard became unavailable")
            holds[agent.key] = {**row, "other_active": len(remaining)}
    finally:
        for key, agent in active.items():
            proofs[key] = service_book.retire(agent)
    return {"links": links, "answers": answers, "holds": holds, "proofs": proofs,
            "elapsed_us": elapsed(start)}


def _audit(
    record: Row, rules: Row, tasks: list[Row], kind: str, truth: dict[str, str],
) -> Counter[str]:
    proof, holds = record["proofs"], record["holds"]
    check(holds.keys() == rules.keys() and record["links"] == {
        k: hash_value(sources(v)) for k, v in rules.items()
    }, "Incomplete dependency index")
    receipts = {k: {"suggested": [], "unknown": []} for k in rules}
    responses = {}
    for q in tasks:
        key = q.get("workflow", "")
        if key not in rules or q["role"] not in rules[key]["roles"]:
            continue
        case = q["id"]
        sign = q["signs"].get(rules[key]["field"])
        action = rules[key]["table"].get(sign)
        check(not action or action == truth[case], "Wrong pre-withdrawal decision")
        responses[case] = {
            "run_id": case, "reason": "matched" if action else "unknown",
            "action": action, "revision": proof[key]["revision"],
        }
        receipts[key]["suggested" if action else "unknown"].append(case)
    check(responses == record["answers"], "Changed decisions")
    service_scoring._audit(proof, rules, receipts)
    counts = controls(receipts, kind)
    for i, key in enumerate(sorted(rules)):
        rule, hold = rules[key], holds[key]
        check(hold["evidence"] == target(rule, kind)
              and hold["stale"] is True and hold["kept"] is True
              and hold["stopped"] == len(rule["roles"]) and type(hold["delay_us"]) is int
              and hold["delay_us"] > 0 and hold["other_active"] == len(rules) - i - 1,
              "Incomplete withdrawal check")
        counts["links"] += len(sources(rule))
        counts["stopped"] += hold["stopped"]
        counts["others_checked"] += hold["other_active"]
        counts["withdraw_us"] += hold["delay_us"]
    check(type(record["elapsed_us"]) is int and record["elapsed_us"] > counts["withdraw_us"],
          "Invalid total time")
    counts["elapsed_us"] += record["elapsed_us"]
    return counts


def run(read: probe_scores.Read, *, folder: Path | None = None, saved: Row | None = None) -> Row:
    check((folder is None) != (saved is None), "Choose a fresh run or a recount")
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    summary = {kind: Counter() for kind in KINDS}
    reports = {}
    for h in range(FOLDS):
        past = [probe_study._strip(q) for q in cases if q["fold"] != h]
        tasks = [probe_study._strip(q) for q in cases if q["fold"] == h]
        labels = {q["id"]: grades[WIKI][q["id"]] for q in past if "workflow" in q}
        ready, paid = execution_methods.authorize(past, labels)
        rules = qualification.per_role(past, ready)
        for kind in KINDS:
            name = f"{kind}-{h}"
            if folder is not None:
                report = execute(folder / (name + ".db"), rules, tasks, kind)
                print("Completed", name, flush=True)
            else:
                assert saved is not None
                report = saved["reports"][name]
            summary[kind].update(_audit(report, rules, tasks, kind, truth))
            summary[kind]["paid"] += paid
            reports[name] = report
    for counts in summary.values():
        check(counts["affected"] == 49 and counts["matched"] == 131
              and counts["unknown"] == 106 and counts["links"] == 348
              and counts["stopped"] == 67 and counts["paid"] == 284, "Changed population")
    return {"reports": reports, "summary": {k: dict(v) for k, v in summary.items()}}


def replay(read: probe_scores.Read) -> Row:
    archive = read("withdrawal")
    check(archive == run(read, saved=archive), "Changed withdrawal receipts")
    return archive["summary"]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    folder = fresh(cli.parse_args().out)
    print("Withdrawal", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    save(folder / "withdrawal.json", run(read, folder=folder))


if __name__ == "__main__":
    main()
