"""Prequential evaluation. Predict before revealing each independent work outcome."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import (
    answer_scoring,
    probe_report,
    probe_scores,
    probe_study,
    probes,
    work_study,
)
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import HOT, WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

READ = ("exact", "mirror", "nearest")
METHODS = ("one", "work", "three", "strict", "person", "role", *READ)
LEVELS = (25, 50, 100)
DRAWS = 20


def choices(past: list[Row], q: Row) -> Row:
    ranked: dict[str, list[tuple[int, str | None]]] = defaultdict(list)
    for field, sign in probes.OPS:
        valid = [r for r in past if r["signs"].get(field) in ("lt", "gt")]
        if not valid or any(
            r["winner"] != ("left" if r["signs"][field] == sign else "right") for r in valid
        ):
            continue
        value = q["signs"].get(field)
        side = None if value not in ("lt", "gt") else ("left" if value == sign else "right")
        evidence = len(valid), side
        ranked["one"].append(evidence)
        sides = set()
        reached = None
        for i, item in enumerate(valid, 1):
            sides.add(item["winner"])
            if i >= 3 and len(sides) == 2:
                reached = i
                break
        if len(sides) == 2:
            ranked["work"].append(evidence)
        if reached is not None:
            ranked["three"].append(evidence)
            if len({r["winner"] for r in valid[reached:] if r["role"] == q["role"]}) == 2:
                ranked["strict"].append(evidence)

    result: Row = {}
    for key in ("one", "work", "three", "strict"):
        best = max((n for n, _ in ranked[key]), default=0)
        top = {answer for n, answer in ranked[key] if n == best}
        result[key] = top.pop() if len(top) == 1 else None
    return result


def stream(
    tasks: list[Row], visible: set[str], answers: dict[str, str], *, crosscheck: bool = False,
) -> Row:
    probes._check(tasks)
    check(visible == answers.keys() and visible <= {q["id"] for q in tasks if "workflow" in q}
          and set(answers.values()) <= set(probes.OUTCOMES), "Unknown routine result")
    by_flow: dict[str, list[Row]] = defaultdict(list)
    output: Row = {key: dict.fromkeys(q["id"] for q in tasks) for key in METHODS}
    for q in tasks:
        if "workflow" not in q:
            continue
        past = by_flow[q["workflow"]]
        key = q["id"]
        actor = int(hash_value(["daily-actor-1", key])[:8], 16) % 4
        row = choices(past, q)
        if crosscheck:
            check(row["three"] == ops._choose(ops._fit(past), q), "SDK proposal changed")
        for name, member in (("role", q["role"]), ("person", actor)):
            row[name] = choices([r for r in past if r[name] == member], q)["work"]
        history = [(r["signs"], r["winner"]) for r in past]
        for mode in READ:
            row[mode] = work_study.lookup(history, q["signs"], mode)
        for kind, prediction in row.items():
            output[kind][key] = prediction
        if key in visible:
            past.append({**q, "person": actor, "winner": answers[key]})
    return output


def events(
    cases: list[Row], i: int, level: int, truth: dict[str, str], *, crosscheck: bool = False,
) -> tuple[list[Row], Row, set[str]]:
    tasks = sorted((probe_study._strip(q) for q in cases),
                   key=lambda q: hash_value(["daily-order-1", i, q["id"]]))
    available = {q["id"] for q in tasks if "workflow" in q and
                 int(hash_value(["daily-receipt-1", i, q["id"]])[:8], 16) % 100 < level}
    disclosed = {k: truth[k] for k in available}
    return tasks, stream(tasks, available, disclosed, crosscheck=crosscheck), available


def grade(rows: list[Row], answers: Row, expert: Row, truth: dict[str, str]) -> Row:
    counts = probe_scores.direct(rows, answers, truth)
    unsupported = sum(a is not None and expert[k] is None for k, a in answers.items())
    proven = sum(a is not None and expert[k] is not None and a == truth[k]
                 for k, a in answers.items())
    return {"right": proven, "wrong": counts["wrong"], "unsupported": unsupported,
            "correct": counts["correct"], "trace": hash_value(answers)}


def trial(cases: list[Row], i: int, level: int, truth: dict[str, str]) -> Row:
    tasks, results, ready = events(cases, i, level, truth, crosscheck=True)
    expert = {q["id"]: q.get("expert") for q in cases}
    stats = {}
    for k, answers in {**results, "expert": expert}.items():
        later = tasks[len(tasks) // 2:]
        tail = {q["id"]: answers[q["id"]] for q in later}
        stats[k] = {**grade(tasks, answers, expert, truth),
                    "later": grade(later, tail, expert, truth)}
    return {"available": len(ready), "order": hash_value([tasks, sorted(ready)]), "stats": stats}


def compare(records: list[Row]) -> Row:
    def passed(row: Row, key: str) -> bool:
        a, b = row["stats"]["work"], row["stats"][key]
        return (a["right"] >= b["right"] + 10 and a["wrong"] <= b["wrong"]
                and a["unsupported"] <= b["unsupported"])
    return {key: sum(passed(r, key) for r in records) for key in (*METHODS, "expert")
            if key != "work"}


def run(read: probe_scores.Read) -> Row:
    raw, _, _, truth = probe_scores.validate(read)
    series = {name: {str(level): [trial(raw[name], i, level, truth) for i in range(DRAWS)]
                     for level in LEVELS} for name in (WIKI, HOT)}
    return {"series": series, "primary": {k: compare(v["50"]) for k, v in series.items()}}


def replay(read: probe_scores.Read) -> Row:
    data = read("daily")
    check(data == run(read), "Different streaming decisions")
    return data["primary"]


def quality(before: Row, records: list[Row]) -> Row:
    check(len(records) == DRAWS, "Include every scheduled order")
    wins = sum(
        20 * (r["gain"] - r["loss"]) >= before["n"]
        and r["gain"] >= 2 * r["loss"] and r["f1"] >= before["f1"]
        for r in records
    )
    return {"wins": wins, "passed": wins >= 16}


def paired(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    current = read("daily")["series"][WIKI]["50"]
    old = probe_report.calls(read, WIKI, cases)
    tail = read("execution")["answers"]
    for row in tail:
        check(row["arm"] == "S" and row["passages"] == 5, "Unexpected fixed baseline")
        answer_scoring.verify(row, with_clips=False)
    original = old + tail
    check([r["id"] for r in original] == sorted(q["id"] for q in cases),
          "Different routine workload")
    before = {"n": len(original), **answer_scoring.summarize(original, with_clips=False)}
    runs = []
    for i in range(DRAWS):
        _, decisions, _ = events(cases, i, 50, truth)
        decisions["expert"] = {q["id"]: q.get("expert") for q in cases}
        check(all(hash_value(outputs) == current[i]["stats"][k]["trace"]
                  for k, outputs in decisions.items()), "Different decisions after grading")
        grade = probe_report.fallback(cases, original, grades[WIKI], decisions)
        check(grade["before"] == before, "Changed model baseline")
        runs.append(grade["after"])
    stats = {}
    for k in (*METHODS, "expert"):
        values = [r[k] for r in runs]
        stats[k] = {
            **quality(before, values),
            **{field: fmean(v[field] for v in values)
               for field in values[0] if field != "role_net"},
        }
    return {"before": before, "methods": stats, "digest": hash_value(runs)}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    folder = fresh(cli.parse_args().out)
    print("Daily", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    record = run(read)
    save(folder / "daily.json", record)
    print(record["primary"])


if __name__ == "__main__":
    main()
