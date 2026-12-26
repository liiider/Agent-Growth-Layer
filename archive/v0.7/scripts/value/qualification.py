"""Publish the same offers with a recorded exam for every simulated role."""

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
    service_book,
    service_scoring,
)
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import SIDES
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.visibility import MASKS


def per_role(past: list[Row], rules: Row) -> Row:
    tasks = {q["id"]: q for q in past}
    results = {}
    for key, spec in rules.items():
        tests = []
        for case in spec["tests"]:
            if case["value"] is None:
                continue
            q = tasks.get(case["evidence"])
            check(q is not None and q["workflow"] == key
                  and q["signs"][spec["field"]] == case["value"],
                  "Different exam case")
            assert q is not None
            tests.append({**case, "role": q["role"]})
        for role in spec["roles"]:
            pair = [t["value"] for t in tests if t["role"] == role]
            check(sorted(pair) == ["gt", "lt"], "Incomplete role exam")
            tests.append({"value": None, "expected": None, "role": role,
                          "evidence": hash_value(["missing", key, role])})
        results[key] = {**spec, "tests": tests}
    return results


def read_field(q: Row, rule: Row, field: str, mask: tuple[str, ...]) -> Row:
    check(rule["code"] == field, "Wrong requested field or version")
    name = rule["field"]
    return {field: q["signs"][name]} if name in mask and name in q["signs"] else {}


def _request(identifier: str, role: str) -> Row:
    return {"actor": "sim_new", "role": role, "run_id": identifier, "allowed_actions": list(SIDES)}


def _handle(active: service_book.Active, q: Row) -> list[Row]:
    revision = active.publication.draft.revision
    jobs = []
    for i, mask in enumerate(MASKS):
        request = _request(f"{q['id']}.{i}", q["role"])
        hint = active.book.required_fact(**request)
        check(hint is not None and hint.revision == revision, "No current matching requirement")
        assert hint is not None
        facts = read_field(q, active.rules, hint.field, mask)
        jobs.append({**request, "facts": facts})
    results = active.book.decide_many(jobs, expected_revision=revision)
    return [row.model_dump(mode="json") for row in results]


def _retire(active: service_book.Active) -> Row:
    book = active.book
    request = _request("late", active.rules["roles"][0])
    hint = book.required_fact(**request)
    check(hint is not None, "Unavailable before withdrawal")
    assert hint is not None
    proof = service_book.retire(active)
    check(book.required_fact(**request) is None, "Requirement survived withdrawal")
    try:
        book.decide(**request, facts={hint.field: "lt"}, expected_revision=hint.revision)
    except ConflictError:
        try:
            book.trace("late")
        except NotFoundError:
            return {**proof, "stale_blocked": True}
    raise ValueError("Stale field was not blocked or created a new receipt")


def execute(db: Path, rules: Row, entries: list[Row]) -> Row:
    check(not db.exists(), "Use a fresh local library")
    start = perf_counter_ns()
    trace, proofs = {}, {}
    active: dict[str, service_book.Active] = {}
    try:
        for key, rule in rules.items():
            agent = service_book.publish(db, key, rule, role_exams=True)
            active[key] = agent
            check(agent.publication.draft.require_role_exams, "Missing role-specific exam")
            request = _request("trial", rule["roles"][0])
            for change in ({"allowed_actions": []}, {"risk_level": "high"}, {"role": "outsider"}):
                check(agent.book.required_fact(**{**request, **change}) is None,
                      "A restricted context requested a field")
        for q in entries:
            agent = active.get(q.get("workflow", ""))
            if agent and q["role"] in agent.rules["roles"]:
                trace[q["id"]] = _handle(agent, q)
    finally:
        for key, agent in active.items():
            proofs[key] = _retire(agent)
    return {"time_us": elapsed(start), "trace": trace, "proof": proofs}


def _audit(
    report: Row, entries: list[Row], rules: Row, manual: Row, truth: dict[str, str],
) -> Counter[str]:
    counts: Counter[str] = Counter()
    receipts = {key: {"suggested": [], "unknown": []} for key in rules}
    proof = report["proof"]
    counts["time_us"] = report["time_us"]
    check(type(counts["time_us"]) is int and counts["time_us"] > sum(
        p["setup_us"] + p["withdraw_us"] for p in proof.values()
    ), "Insufficient timing")
    for key, rule in rules.items():
        check(proof[key]["stale_blocked"] is True, "Stale request accepted")
        counts["blocked"] += 1
        counts["exams"] += len(rule["tests"])
        counts["roles"] += len(rule["roles"])
    eligible = set()
    for q in entries:
        key = q.get("workflow", "")
        if key not in rules or q["role"] not in rules[key]["roles"]:
            continue
        eligible.add(q["id"])
        field, sign = manual[key]
        check(field == rules[key]["field"] and rules[key]["table"][sign] == "left",
              "Examined field differs from the independent reference")
        for i, (mask, row) in enumerate(zip(MASKS, report["trace"][q["id"]], strict=True)):
            seen = field in mask and q["signs"].get(field) in ("lt", "gt")
            expected = truth[q["id"]] if seen else None
            run_id = f"{q['id']}.{i}"
            reason = "matched" if seen else "unknown"
            check(row == {"run_id": run_id, "revision": proof[key]["revision"],
                          "reason": reason, "action": expected}, "Unexpected masked reply")
            receipts[key]["suggested" if seen else "unknown"].append(run_id)
            counts[reason] += 1
    check(eligible == report["trace"].keys(), "Unexpected recipient role")
    service_scoring._audit(proof, rules, receipts)
    return counts


def run(read: probe_scores.Read, *, folder: Path | None = None, saved: Row | None = None) -> Row:
    check((folder is None) != (saved is None), "Choose an isolated trial or existing receipts")
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    reference = read("visibility")
    check(reference["source"] == hash_value(cases), "Different inputs")
    receipts, totals = {}, Counter()
    for h in range(FOLDS):
        past = [probe_study._strip(q) for q in cases if q["fold"] != h]
        tasks = [probe_study._strip(q) for q in cases if q["fold"] == h]
        labels = {q["id"]: grades[WIKI][q["id"]] for q in past if "workflow" in q}
        ready, paid = execution_methods.authorize(past, labels)
        rules = per_role(past, ready)
        if folder is not None:
            report = execute(folder / f"role-{h}.db", rules, tasks)
            print("Completed fold", h, flush=True)
        else:
            assert saved is not None
            report = saved["receipts"][str(h)]
        totals.update(_audit(report, tasks, rules, reference["rules"], truth))
        totals["paid"] += paid
        receipts[str(h)] = report
    check(totals["paid"] == 284 and totals["roles"] == 67 and totals["exams"] == 201
          and totals["matched"] == 524 and totals["unknown"] == 1372
          and totals["blocked"] == 49, "Unexpected deployment")
    return {"summary": dict(totals), "receipts": receipts}


def replay(read: probe_scores.Read) -> Row:
    record = read("qualification")
    check(run(read, saved=record) == record, "Changed handover")
    return record["summary"]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    folder = fresh(cli.parse_args().out)
    print("Qualification", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    save(folder / "qualification.json", run(read, folder=folder))


if __name__ == "__main__":
    main()
