"""Recount role qualifications, live decision logs and prior fixed short answers."""

from benchmark.protocol import check
from scripts.value import onboard_run, onboarding, probe_report, probe_scores
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI


def summary(record: Row) -> Row:
    receipts = record["receipts"]
    check(receipts.keys() == {str(i) for i in range(FOLDS)}, "Missing live fold")
    proofs = [v for g in receipts.values() for v in g["proof"].values()]
    tasks = [k for g in receipts.values() for k in g["trace"]]
    check(bool(proofs) and len(tasks) == len(set(tasks)) == 1000, "Incomplete live replay")
    return {
        "decisions": len(tasks), "reports": len(proofs),
        "contributions": sum(len(v["sources"]) for v in proofs),
        "direct": sum(len(v["suggested"]) for v in proofs),
        "unknown": sum(len(v["unknown"]) for v in proofs),
        "blocked": sum(v["blocked"] for v in proofs),
        "withdrawn": sum(v["withdrawn"] for v in proofs),
        "setup_us": sum(v["setup_us"] for v in proofs),
        "retire_us": sum(v["withdraw_us"] for v in proofs),
    }


def improved(before: Row, result: Row) -> bool:
    return (10 * (result["gain"] - result["loss"]) >= before["n"]
            and result["f1"] >= before["f1"] and result["gain"] >= 2 * result["loss"])


def replay(read: probe_scores.Read) -> Row:
    stored = read("onboarding")
    live = summary(stored)
    rerun, choices = onboard_run.run(read, prior=stored["receipts"])
    check(stored == rerun, "Changed approvals or proposals")
    groups = stored["summary"]
    recorded = groups["0"]["results"]["D"]
    check(live["direct"] == recorded["correct"] + recorded["wrong"], "Wrong receipt count")
    passed = [groups[str(i)]["passed"] for i in range(5)]
    direct = [g["results"] for g in groups.values()]
    tests = {k: sum(g["D"]["correct"] >= g[k]["correct"] + 10
                    and g["D"]["wrong"] <= g[k]["wrong"] for g in direct)
             for k in onboarding.ARMS if k != "D"}
    cases = read("probe-inputs")["sources"][WIKI]
    old = probe_report.calls(read, WIKI, cases)
    results = probe_report.fallback(cases, old, read("probe-grades")[WIKI], choices)
    return {"live": live, "saved": passed[0] and sum(passed) >= 4,
            "stronger": improved(results["before"], results["after"]["D"]),
            "vs": tests, "fallback": results}
