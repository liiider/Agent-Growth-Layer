"""Verify a review schedule and reuse only model calls with identical prompts."""

from benchmark.protocol import check, hash_value
from scripts.value import panel_study, probe_report, probe_scores, probe_study
from scripts.value.decisions import Row
from scripts.value.panel_study import MAIN


def gate(passed: list[bool], before: Row, result: Row) -> bool:
    return (passed[0] and sum(passed) >= 4
            and 10 * (result["gain"] - result["loss"]) >= before["n"]
            and result["f1"] >= before["f1"] and result["gain"] >= 2 * result["loss"])


def comparison(summary: Row, name: str) -> Row:
    groups = [r["scores"][name]["trials"] for r in summary["seeds"].values()]
    return {k: sum(g[MAIN]["correct"] >= g[k]["correct"] + 10
                   and g[MAIN]["wrong"] <= g[k]["wrong"] for g in groups)
            for k in groups[0] if k != MAIN and (k.endswith(".40") or k in ("own", "all"))}


def replay(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    artifact = read("panel")
    record, choices = panel_study.run(raw, truth)
    check(artifact["source"] == hash_value(grades) and artifact["summary"] == record,
          "Changed seeded outputs or withdrawal checks")
    results = {}
    for name in probe_study.SOURCES:
        cases = raw[name]
        expert = {q["id"]: q.get("expert") for q in cases}
        old = probe_report.calls(read, name, cases)
        fallback = probe_report.fallback(cases, old, grades[name], {**choices, "expert": expert})
        passed = [g["scores"][name]["passed"] for g in record["seeds"].values()]
        results[name] = {
            "proposals": passed, "comparisons": comparison(record, name),
            "signal": gate(passed, fallback["before"], fallback["after"][MAIN]),
            "fallback": fallback,
        }
    return {"trials": results, "flips": record["flips"], "minimum": record["minimum"]}
