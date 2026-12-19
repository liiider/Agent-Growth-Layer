"""Measure whether the checks detect different decisions and whether they detect errors."""

from collections import Counter, defaultdict
from collections.abc import Callable

from benchmark.protocol import check, hash_value
from scripts.value import probe_study as study
from scripts.value import probes, procedure_inputs, reading_scores
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedures import ROLES, SIDES

SENSORS = ("actions", "correctness")
Read = Callable[[str], Row]


def validate(read: Read) -> tuple[Row, Row, Row, dict[str, str]]:
    raw, lock, grades = (read("probe-" + k) for k in ("inputs", "orders", "grades"))
    rows = raw["sources"]
    check(raw["version"] == study.PROTOCOL and lock["lock"] == hash_value(raw)
          and grades["lock"] == hash_value(lock) and rows.keys() == set(study.SOURCES)
          and set(lock["selections"]) == {str(i) for i in range(FOLDS)},
          "Incomplete study")
    truth = {}
    all_keys = set()
    for name, cases in rows.items():
        prompts = read(name + "-reading")
        originals = read("ranking")["studies"][name]["rows"]
        check(prompts["keys"] == [q["id"] for q in cases] and len(cases) == 1000
              and grades[name].keys() == {q["id"] for q in cases if "options" in q},
              "Wrong cases")
        for q, prev in zip(cases, originals, strict=True):
            key = q["id"]
            old = prompts["samples"][key]
            procedure_inputs.validate({k: v for k, v in q.items() if k != "fold"}, training=False)
            check(key not in all_keys and q["prompt"] == old["prompt"]
                  and q["fold"] == prev["fold"] and q.get("options", {}).get(q.get("expert"))
                  == old["expert"], "Wrong excerpts or provenance")
            all_keys.add(key)
            if "options" in q:
                marks = grades[name][key]
                for side, digest in q["options"].items():
                    reading_scores._grade(marks[side], digest)
                check(len({v["reference_sha256"] for v in marks.values()}) == 1,
                      "Inconsistent reference")
                truth[key] = study.winner(marks)
    return rows, lock["selections"], grades, truth


def differences(batch: list[Row], past: list[Row], truth: dict[str, str]) -> Row:
    result = {}
    for key in SENSORS:
        def pairs(q: Row, graded: bool = key == "correctness") -> set[probes.Difference]:
            return probes.separation(q, truth[q["id"]] if graded and "workflow" in q else None)

        available = {q["id"]: pairs(q) for q in past}
        totals = Counter(d for q in batch for d in pairs(q))
        known = {p for diff in available.values() for p in diff}
        result[key] = available, totals, sum(totals[d] for d in known)
    return result


def sensitivity(evidence: Row, chosen: list[str]) -> Row:
    result = {}
    for key, (past, totals, seen) in evidence.items():
        check(set(chosen) <= past.keys() and len(set(chosen)) == len(chosen), "Not a teaching case")
        tested = {d for k in chosen for d in past[k]}
        result[key] = {
            "total": totals.total(), "detected": sum(totals[d] for d in tested), "seen": seen,
            "pairs": len(totals), "tested": len(tested & totals.keys()),
        }
    return result


def direct(rows: list[Row], choices: Row, truth: dict[str, str]) -> Row:
    check(choices.keys() == {r["id"] for r in rows}, "Wrong denominator")
    roles = {k: [0, 0] for k in ROLES}
    for row in rows:
        key = row["id"]
        choice = choices[key]
        if choice is None:
            continue
        check(key in truth and choice in SIDES, "No judgement for this choice")
        roles[row["role"]][int(choice != truth[key])] += 1
    correct, wrong = (sum(v[i] for v in roles.values()) for i in range(2))
    return {"n": len(rows), "correct": correct, "wrong": wrong,
            "abstained": len(rows) - correct - wrong, "roles": roles}


def compare_coverage(arms: Row) -> Row:
    def passes(seed: str, limit: int, gap: int) -> bool:
        group = arms[seed]
        for feature in SENSORS:
            lead = group[f"weighted.{limit}"][feature]
            best = max(group[m + ".20"][feature]["detected"] for m in probes.METHODS[1:])
            if not lead["total"] or 100 * (lead["detected"] - best) < gap * lead["total"]:
                return False
        return True

    pooled = arms["0"]["weighted.20"]
    enough = all(0 < 95 * pooled[k]["total"] <= 100 * pooled[k]["detected"] for k in SENSORS)
    half = [passes(str(i), 10, 0) for i in study.SEEDS]
    large = [passes(str(i), 20, 5) for i in study.SEEDS]
    return {"both": enough, "smaller": half, "large": large,
            "halved": sum(half) >= 4, "increment": sum(large) >= 4}


def _lesson_ids(method: str, order: Row) -> list[str]:
    if "." in method:
        name, limit = method.split(".")
        return order[name][:int(limit)]
    if method in ("full", "sdk"):
        return order["random"]
    if method == "complete":
        return order["weighted"]
    return order["single" if method == "single" else "weighted"][:20]


def collect(raw: Row, sealed: Row, truth: dict[str, str]) -> tuple[Row, Row, Row]:
    choices, tests, costs = {}, {}, {}
    for seed in study.SEEDS:
        s = str(seed)
        guesses: Row = defaultdict(dict)
        panels: Row = {name: {} for name in study.SOURCES}
        bills: Row = defaultdict(list)
        for held in range(FOLDS):
            history, batch, single = study.divide(raw, held)
            review = study.order(history, single, seed)
            result = study.recommend(history, batch, review, truth.__getitem__)
            expected = {"order": hash_value(review), "choices": hash_value(result)}
            check(sealed[str(held)][s] == expected, "Unsealed history or output")
            for method, picks in result.items():
                guesses[method].update({q["id"]: v for q, v in zip(batch, picks, strict=True)})
                bills[method].append(len(_lesson_ids(method, review)))
            for name in study.SOURCES:
                cases = [q for q in raw[name] if q["fold"] == held]
                values = differences(cases, history, truth)
                for method in result:
                    if "." not in method and method not in ("complete", "full"):
                        continue
                    chosen = _lesson_ids(method, review)
                    checks = sensitivity(values, chosen)
                    target = panels[name].setdefault(method, {k: Counter() for k in SENSORS})
                    for k in SENSORS:
                        target[k].update(checks[k])
        choices[s], tests[s], costs[s] = guesses, panels, bills
    return choices, tests, costs
