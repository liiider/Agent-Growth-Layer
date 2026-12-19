"""Verify the distributed exams, the unabridged denominator and the joint spending cap."""

from benchmark.protocol import check
from scripts.value import allocation_study as study
from scripts.value import onboard_report, probe_report, probe_scores
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI


def changes(proposed: Row, before: Row) -> Row:
    check(proposed.keys() == before.keys(), "Mismatched recipient population")
    result = {"extra": 0, "missing": 0, "opposite": 0}
    for k, old in before.items():
        new = proposed[k]
        if new != old:
            result["extra" if old is None else "missing" if new is None else "opposite"] += 1
    return result


def count(record: Row) -> Row:
    results = list(record["summary"].values())
    return {"vs": {key: sum(v["vs"][key] for v in results) for key in results[0]["vs"]},
            "previous": sum(r["previous"] for r in results)}


def replay(read: probe_scores.Read) -> Row:
    initial = read("allocation")
    live = onboard_report.summary(initial)
    record, decisions = study.run(read, prior=initial["receipts"])
    check(initial == record, "Amended teaching or independent tests")
    stats = record["summary"]["0"]["results"][study.PRIMARY]
    check(live["direct"] == stats["correct"] + stats["wrong"], "Missing actual reports")
    cases = read("probe-inputs")["sources"][WIKI]
    old = probe_report.calls(read, WIKI, cases)
    result = probe_report.fallback(cases, old, read("probe-grades")[WIKI], decisions)
    main = decisions[study.PRIMARY]
    return {"live": live, "trials": count(record),
            "transfers": {k: changes(main, v) for k, v in decisions.items() if k != study.PRIMARY},
            "model": onboard_report.improved(result["before"], result["after"][study.PRIMARY]),
            "fallback": result}
