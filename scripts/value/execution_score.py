"""Rebuild each rule, check the live receipts, and price only model calls actually required."""

from pathlib import Path
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import (
    allocation_study,
    answer_scoring,
    answers,
    onboard_report,
    onboard_run,
    probe_report,
    probe_scores,
    probe_study,
)
from scripts.value import execution_methods as methods
from scripts.value.decisions import Row, prompt_hash
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.team import elapsed

META = {"protocol": methods.PROTOCOL, "baseline": answers.META}
COST = ("input_tokens", "output_tokens", "elapsed_us")


def rollout(
    read: probe_scores.Read, *, folder: Path | None = None, saved: Row | None = None,
) -> tuple[Row, list[methods.Question]]:
    check((folder is None) != (saved is None), "Select a new or a recorded handover")
    raw, _, grades, _ = probe_scores.validate(read)
    receipts, costs, questions = {}, [], []
    for held in range(FOLDS):
        past = [probe_study._strip(q) for q in raw[WIKI] if q["fold"] != held]
        tasks = [probe_study._strip(q) for q in raw[WIKI] if q["fold"] == held]
        past_grades = {q["id"]: grades[WIKI][q["id"]] for q in past if "workflow" in q}
        rules, paid = methods.authorize(past, past_grades)
        questions.extend(methods.questions(past, tasks, rules))
        if folder is not None:
            start = perf_counter_ns()
            entry = onboard_run._live(folder, tasks, rules, held)
            entry["total_us"] = elapsed(start)
        else:
            assert saved is not None
            entry = saved["receipts"][str(held)]
        onboard_run._audit(tasks, rules, entry)
        check(type(entry["total_us"]) is int and entry["total_us"] > sum(
            p["setup_us"] + p["withdraw_us"] for p in entry["proof"].values()
        ), "Insufficient book time")
        receipts[str(held)] = entry
        costs.append(paid)
    result = {"receipts": receipts, "costs": costs}
    check(saved is None or saved == result, "Changed live record")
    stats = onboard_report.summary(result)
    check(stats["direct"] == 131 and stats["unknown"] == 106 and len(questions) == 237
          and costs == read("spending")["runs"][0]["stats"]["greedy.60"]["paid"],
          "Different coverage, set of questions, or bills")
    return result, questions


def _read(items: list[methods.Question], traces: list[Row]) -> Row:
    outputs = {}
    for i, (req, row) in enumerate(zip(methods.requests(items), traces, strict=True)):
        key, arm, reverse, prompt = req
        check(row.keys() == {"call", "prompt_sha256", "letter", *COST}
              and row["call"] == i and row["prompt_sha256"] == prompt_hash(prompt)
              and row["letter"] in methods.CODES
              and all(type(row[k]) is int and row[k] > 0 for k in COST)
              and row["output_tokens"] == 1 and row["input_tokens"] < 4096,
              "Different model choice, prompt, or meter")
        side = methods.CODES[row["letter"]]
        outputs.setdefault(key, {})[arm, reverse] = (None if side == "unknown" else side, row)
    return outputs


def unpack(items: list[methods.Question], traces: list[Row], active: Row) -> tuple[Row, Row, Row]:
    outputs = _read(items, traces)
    arms = (*methods.METHODS, "F", "R", "hybrid")
    predictions: Row = {k: dict.fromkeys(active) for k in arms}
    report: Row = {arm: dict.fromkeys(("right", "wrong", "stop", "unsafe", "unsafe_flip",
                                      "both", "changed", "flip_right"), 0) for arm in arms}
    costs: Row = {k: {} for k in arms}
    for item in items:
        key = item.key
        expected = active[key]
        for reverse in (False, True):
            target = methods.flip(item.signs) if reverse else item.signs
            choices = {k: methods.lookup(item.history, target, k) for k in methods.METHODS}
            for method in ("F", "R"):
                choices[method], call = outputs[key][method, reverse]
                if expected and not reverse:
                    costs[method][key] = call
            choices["hybrid"] = choices["mirror"] or choices["F"]
            if not choices["mirror"] and expected and not reverse:
                costs["hybrid"][key] = costs["F"][key]
            for arm, choice in choices.items():
                stats = report[arm]
                if not expected:
                    stats["unsafe_flip" if reverse else "unsafe"] += int(choice is not None)
                elif not reverse:
                    predictions[arm][key] = choice
                    stats["stop" if not choice else "right" if choice == expected else "wrong"] += 1
                else:
                    normal = predictions[arm][key]
                    equivalent = methods.REVERSE[choice] if choice else None
                    stats["changed"] += int(normal != equivalent)
                    stats["both"] += int(normal == equivalent == expected)
                    stats["flip_right"] += int(equivalent == expected)
    return predictions, costs, report


def bill(cost: Row, subset: set[str]) -> Row:
    used = [cost[k] for k in subset if k in cost]
    return {"calls": len(used), **{k: sum(v[k] for v in used) for k in COST}}


def compare(primary: Row, other: Row, calls: int) -> Row:
    gain = primary["correct"] - other["correct"]
    quality = primary["f1"] >= other["f1"]
    return {"delta": gain, "better": gain >= 10 and quality,
            "saves": gain >= 0 and quality and calls > 0}


def summary(cases: list[Row], old: list[Row], grades: Row, choices: Row, costs: Row) -> Row:
    targets = {r["id"] for r in old}
    result = probe_report.fallback(cases, old, grades, choices)
    before, after = result["before"], result["after"]
    for method, data in after.items():
        more = bill(costs.get(method, {}), targets)
        data.update({
            "extra": more["calls"], "calls": len(old) - data["replaced"] + more["calls"],
            "net_input": data["input_saved"] - more["input_tokens"],
            "net_time_us": data["time_saved_us"] - more["elapsed_us"],
            "added": more,
        })
    result["comparisons"] = {k: compare(after["sdk"], v, v["extra"])
                             for k, v in after.items() if k != "sdk"}
    main = after["sdk"]
    margin = 10 if len(old) == 1000 else 5
    result["passed"] = bool(main["f1"] >= before["f1"] and main["gain"] >= 2 * main["loss"]
                            and 100 * (main["gain"] - main["loss"]) >= margin * len(old))
    return result


def replay(data: Row, read: probe_scores.Read) -> Row:
    check(data["meta"] == META and set(data) == {"meta", "deployment", "choices", "answers",
                                                  "summary"}, "Unexpected execution study")
    record, items = rollout(read, saved=data["deployment"])
    current = {k: q[0] for visit in record["receipts"].values() for k, q in visit["trace"].items()}
    choices, costs, stress = unpack(items, data["choices"], current)
    cases = read("probe-inputs")["sources"][WIKI]
    grades = read("probe-grades")[WIKI]
    original = probe_report.calls(read, WIKI, cases)
    tail = data["answers"]
    for row in tail:
        check(row["arm"] == "S" and row["passages"] == 5, "Wrong model baseline")
        answer_scoring.verify(row, with_clips=False)
    check([r["id"] for r in original + tail] == sorted(r["id"] for r in cases)
          and len(tail) == 400, "Wrong allocation of old and additional model results")
    archive, prev = allocation_study.run(read, prior=read("allocation")["receipts"])
    check(archive == read("allocation"), "Different earlier trials")
    choices.update(sdk=current, local=prev["own.60"],
                   expert={q["id"]: q.get("expert") for q in cases})
    results = {
        "full": summary(cases, original + tail, grades, choices, costs),
        "new": summary(cases, tail, grades, choices, costs),
    }
    return {"calls": len(data["choices"]) + len(tail), "stress": stress,
            "meters": {k: sum(e[k] for e in data["choices"]) for k in COST},
            "library_us": sum(g["total_us"] for g in record["receipts"].values()),
            "live": onboard_report.summary(record), "trials": results,
            "signal": all(r["passed"] for r in results.values()), "decisions": hash_value(choices)}
