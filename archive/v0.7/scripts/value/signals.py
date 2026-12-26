"""A report requests an inspection. It never amends a rule, answer, or permission."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import panel_study, probe_scores, probes, review_panel
from scripts.value import probe_study as study
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import HOT, WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

RATES = (0, 25, 50, 75, 100)
NAMES = ("source", "decision", "operation", "every", "raw_decision", "raw_operation")


def option(q: Row, digest: str) -> str | None:
    picks = [k for k, v in q.get("options", {}).items() if v == digest]
    return picks[0] if len(picks) == 1 else None


def visible(k: str, rate: int) -> bool:
    check(rate in RATES, "Unknown reporting rate")
    return int(hash_value(["review-report-1", k])[:8], 16) % 100 < rate


def flags(plans: Row, q: Row, answer: str, revision: bool) -> dict[str, bool]:
    check(answer in probes.OUTCOMES, "Require a report")
    observed = ops._choose(plans, q)
    conflict = bool(observed and answer != observed)
    plan = plans.get(q.get("workflow", ""))
    suggestions = set()
    if plan:
        for op in plan.operations:
            sign = q["signs"].get(op.field)
            if sign in ("lt", "gt"):
                suggestions.add("left" if (sign == "lt") == (op.direction == "min") else "right")
    rejected = bool(suggestions - {answer})
    check(not conflict or rejected, "Lost a recognized disagreement")
    return {"source": revision, "decision": revision or conflict,
            "operation": revision or rejected, "every": True,
            "raw_decision": conflict, "raw_operation": rejected}


def _outputs(read: probe_scores.Read, cases: list[Row]) -> dict[str, str | None]:
    old = [r for portion in ("answers", "effect") for r in read(WIKI + "-" + portion)["rows"]
           if r["arm"] == "S"]
    keys = sorted(q["id"] for q in cases)
    check([q["id"] for q in old] == keys[:100] + keys[200:600], "Wrong model sources")
    index = {q["id"]: q for q in cases}
    check(all(q["prompt_sha256"] == index[q["id"]]["prompt"] for q in old), "Different passages")
    return {q["id"]: option(index[q["id"]], q["prediction_sha256"]) for q in old}


def _measured(
    history: list[Row], extra: list[Row], chosen: list[str], plans: Row, truth: dict[str, str],
    outputs: dict[str, str | None],
) -> Row:
    result = {}
    for name in ("model", "outside"):
        items = [q for q in history if q["id"] not in chosen and q["id"] in outputs]
        if name == "outside":
            items = extra
        trace = Counter()
        for q in items:
            k = q["id"]
            predicted = ops._choose(plans, q)
            answer = truth.get(k) if name == "outside" else outputs[k]
            wrong = bool(predicted and predicted != truth[k])
            trace.update(total=1, decision=bool(predicted), wrong=wrong, reported=bool(answer))
            if not answer:
                continue
            trial = flags(plans, q, answer, False)
            trace.update(dict(comparable=bool(predicted), inaccurate=answer != truth[k],
                              checked=trial["decision"],
                              caught=trial["decision"] and wrong, extra=trial["operation"]
                              and not trial["decision"], noise=trial["decision"] and not wrong))
        result[name] = dict(trace)
    return result


def _events(
    history: list[Row], tasks: list[Row], truth: dict[str, str], selected: list[str],
    all_ids: list[str], plans: Row,
) -> list[Row]:
    events = []
    for flow, group in review_panel.groups(history).items():
        keys = {q["id"] for q in group}
        entire = [k for k in all_ids if k in keys]
        small = [k for k in selected if k in keys]
        subset = [q for q in tasks if q.get("workflow") == flow]
        for q in group:
            k = q["id"]
            check(truth[k] in ops.SIDES, "Unknown original action")
            opposite = "right" if truth[k] == "left" else "left"
            a, b, _ = panel_study._event(group, subset, entire, truth, k)
            x, y, _ = panel_study._event(group, subset, small, truth, k)
            events.append({"id": k, "plan": bool(a), "effect": bool(b),
                           "prior_plan": bool(x), "prior_effect": bool(y),
                           "changed": flags(plans, q, opposite, k in small),
                           "normal": flags(plans, q, truth[k], False)})
    return events


def count(events: list[Row], rate: int) -> Row:
    totals = Counter()
    strategies: dict[str, Counter[str]] = {name: Counter() for name in NAMES}
    for event in events:
        revision = event["changed"]["source"]
        seen = revision or visible(event["id"], rate)
        effect = event["effect"]
        totals.update(dict(n=1, changed=event["plan"], effect=effect, included=revision, known=seen,
                           eligible=seen and effect, missed=effect and not event["prior_effect"]))
        for name, ctr in strategies.items():
            found = seen and event["changed"][name]
            normal = seen and not revision and event["normal"][name]
            ctr.update(dict(found=found, changed=found and event["plan"], effect=found and effect,
                            missed=not found and effect, unused=found and not effect,
                            normal=normal))
    return {"events": dict(totals), "controls": {k: dict(v) for k, v in strategies.items()}}


def run(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    outputs = _outputs(read, raw[WIKI])
    reports = {}
    for method in (panel_study.MAIN, "complete"):
        events = []
        observed = {"model": Counter(), "outside": Counter()}
        for held in range(FOLDS):
            history, _, _ = study.divide(raw, held)
            orders = panel_study.choose(review_panel.sequences(history, 0))
            keys = orders[method]
            original = ops._fit(probes.learn(history, keys, truth.__getitem__))
            batch, outside = ([study._strip(q) for q in raw[s] if q["fold"] == held]
                              for s in (WIKI, HOT))
            data = _measured(history, outside, keys, original, truth, outputs)
            for name, part in data.items():
                observed[name].update(part)
            events.extend(_events(history, batch, truth, keys, orders["all"], original))
        results = {str(rate): count(events, rate) for rate in RATES}
        full = results["100"]
        tests = full["controls"]
        operation, simple = tests["operation"], tests["decision"]
        passed = not operation["missed"] and 5 * operation["normal"] <= tests["every"]["normal"]
        increment = (operation["effect"] >= simple["effect"] + 5
                     and operation["normal"] <= simple["normal"])
        reports[method] = {"rates": results, "observations": observed, "checks": hash_value(events),
                           "passed": passed, "increment": increment}
    return {"source": hash_value(grades), "results": reports}


def replay(read: probe_scores.Read) -> Row:
    report = read("signals")
    check(report == run(read), "Report coverage changed")
    data = report["results"][panel_study.MAIN]
    events = read("panel")["summary"]["flips"]
    example = data["rates"]["100"]["events"]
    check(example["n"] == events["events"] and example["included"] == events["observed"]
          and example["effect"] == events["full_impact"]
          and example["missed"] == events["missed_output"], "Different event set")
    return report["results"]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Notifications", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    save(folder / "signals.json", run(read))


if __name__ == "__main__":
    main()
