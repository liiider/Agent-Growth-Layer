"""Recount a selective answer reader and its actual fallback, keeping every task."""

import re
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as score
from scripts.value import field_fit as ff
from scripts.value import field_spans, reading_study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit

ARMS = ("model", "expert", "personal", "team", "rotated", "top",
        "manual_team", "manual_personal", "manual_rotated")


def selected(sample: Row, floors: Row, method: str) -> str | None:
    check(method in ARMS, "Invalid procedure")
    if method == "model":
        return None
    if method == "expert" or method.startswith("manual_") and sample["expert"]:
        return "expert" if sample["expert"] else None
    if method == "top":
        return "team" if sample["team"]["value"] else None
    layer = method.removeprefix("manual_")
    top, minimum = sample[layer], floors[layer]
    return layer if (top["value"] and minimum is not None and top["top"] >= minimum) else None


def valid(high: int, second: int, matched: bool | None) -> None:
    check(type(high) is type(second) is int and -1 <= second <= high <= 1000
          and ((type(matched) is bool) if high > second else matched is None),
          "Impossible score or tie")


def _digest(key: str) -> bool:
    return bool(re.fullmatch(r"[a-f0-9]{64}", key))


def _grade(mark: Row, key: str) -> None:
    check(mark.keys() == {"prediction", "reference", "overlap", "abstained", "exact",
                          "answer_sha256", "prediction_sha256", "reference_sha256"}
          and key == mark["prediction_sha256"] and not mark["abstained"]
          and type(mark["exact"]) is bool and type(mark["prediction"]) is int
          and type(mark["reference"]) is int and type(mark["overlap"]) is int
          and _digest(key) and _digest(mark["reference_sha256"]) and _digest(mark["answer_sha256"])
          and 0 <= mark["overlap"] <= min(mark["reference"], mark["prediction"])
          and mark["prediction"] > 0 and mark["exact"] == (key == mark["reference_sha256"])
          and (not mark["exact"] or mark["prediction"] == mark["reference"] == mark["overlap"]),
          "Unexpected value grade")


def validate(record: Row, grades: Row, ranking: Row) -> dict[str, int]:
    keys = record["keys"]
    samples, marks = record["samples"], grades["scores"]
    check(record["protocol"] == reading_study.PROTOCOL and record["cap"] == field_spans.CAP
          and record["source"] == hash_value(ranking) and grades["lock"] == hash_value(record)
          and set(keys) == marks.keys() == samples.keys() and len(keys) == len(samples)
          and record["audit"].keys() == {str(i) for i in range(FOLDS)}, "Different study scope")
    folds = {k: r["fold"] for k, r in zip(keys, ranking["rows"], strict=True)}
    for k, q in samples.items():
        check(_digest(k) and _digest(q["prompt"]) and 0 <= q["n"] <= field_spans.CAP
              and marks[k].keys() == {"expert", *ff.METHODS}, "Missing choices")
        for method, mark in marks[k].items():
            if method == "expert":
                choice = q[method]
            else:
                proposal = q[method]
                choice = proposal["value"]
                valid(proposal["top"], proposal["next"], True if choice else None)
                places = proposal["source"]
                check(places == sorted(set(places)) and bool(places) == bool(choice)
                      and all(type(pos) is int and 0 <= pos < 5 for pos in places)
                      and type(proposal["known"]) is bool and (choice or not proposal["known"]),
                      "Invalid source")
            if choice:
                _grade(mark, choice)
            else:
                check(mark is None, "Answer without source")
    for i in range(FOLDS):
        one, train, valid_fold, _ = crossfit(i)
        plans = record["audit"][str(i)]
        check(plans.keys() == set(ff.METHODS), "Missing fitting strategy")
        for method, plan in plans.items():
            valid_keys = [k for k in keys if folds[k] == valid_fold]
            uses = (one,) if method == "personal" else train
            model = plan["model"]
            n = sum(f in uses for f in folds.values())
            check(plan["fit"] == list(uses) and plan["tasks"] == n
                  and [q[0] for q in plan["validation"]] == valid_keys
                  and 0 <= model["relevant"] <= model["samples"] <= field_spans.CAP * n,
                  "Training or calibration changed")
            if model["artifact"]:
                check(_digest(model["artifact"]) and 0 < model["relevant"] < model["samples"]
                      and model["training_us"] > 0 and model["prediction_us"] > 0,
                      "Incorrect learner")
            else:
                check(model["relevant"] in (0, model["samples"]) and plan["floor"] is None,
                      "Missing learner")
            passed = []
            for _, high, second, ok in plan["validation"]:
                valid(high, second, ok)
                if ok is not None:
                    passed.append([high, ok])
            check(plan["floor"] == ff.threshold(passed), "Threshold changed")
    return folds


def signal(initial: Row, result: Row) -> bool:
    difference = result["correct"] - initial["correct"]
    better = 100 * difference >= 5 * initial["n"] and result["gain"] >= 2 * result["loss"]
    cheaper = result["saved"] >= 0.25 and result["time"] >= 0.20 and difference >= 0
    return (result["chosen"] > 0 and 5 * result["right"] >= 4 * result["chosen"]
            and result["f1"] >= initial["f1"] and (better or cheaper))


def _direct(record: Row, marks: Row, folds: dict[str, int]) -> tuple[Row, Row]:
    chosen = {}
    direct = {}
    cutoffs = {int(i): {k: p["floor"] for k, p in group.items()}
               for i, group in record["audit"].items()}
    for arm in ARMS:
        result, correct = {}, []
        old, novel, trace = 0, 0, [[0, 0] for _ in range(FOLDS)]
        for key, sample in record["samples"].items():
            method = selected(sample, cutoffs[folds[key]], arm)
            if method:
                result[key] = marks[key][method]
                good = result[key]["exact"]
                correct.append(good)
                trace[folds[key]][0] += 1
                trace[folds[key]][1] += good
                if method != "expert":
                    old += sample[method]["known"]
                    novel += good and not sample[method]["known"]
        chosen[arm] = result
        direct[arm] = {"chosen": len(correct), "right": sum(correct), "folds": trace,
                       "known_predictions": old, "novel_correct": novel}
    return chosen, direct


def _measure(calls: list[Row], choices: Row, folds: dict[str, int]) -> Row:
    tokens = sum(r["input_tokens"] for r in calls)
    times = sum(r["elapsed_us"] for r in calls)
    signals, by_method, flags = {}, {}, {}
    for method, table in choices.items():
        originals = [r for r in calls if r["id"] in table]
        outcomes = [table.get(r["id"], r) for r in calls]
        flags[method] = [v["exact"] for v in outcomes]
        selected_right = sum(table[r["id"]]["exact"] for r in originals)
        by_method[method] = {
            "n": len(calls), "correct": sum(flags[method]),
            "f1": fmean(map(score._f1, outcomes)), "chosen": len(originals),
            "right": selected_right,
            "gain": sum(not r["exact"] and table[r["id"]]["exact"] for r in originals),
            "loss": sum(r["exact"] and not table[r["id"]]["exact"] for r in originals),
            "fold_net": [sum(table[r["id"]]["exact"] - r["exact"]
                             for r in originals if folds[r["id"]] == i) for i in range(FOLDS)],
            "saved": sum(r["input_tokens"] for r in originals) / tokens,
            "time": sum(r["elapsed_us"] for r in originals) / times,
        }
    for method, values in by_method.items():
        signals[method] = signal(by_method["model"], values)
    relative = {}
    team = by_method["manual_team"]
    for m in ("expert", "manual_personal", "manual_rotated"):
        pairs = list(zip(flags[m], flags["manual_team"], strict=True))
        gain, loss = pairs.count((False, True)), pairs.count((True, False))
        relative[m] = {"gain": gain, "loss": loss, "signal": (
            100 * (gain - loss) >= 2 * len(calls) and team["f1"] >= by_method[m]["f1"])}
    return {"arms": by_method, "signal": signals, "combined": relative}


def replay(record: Row, grades: Row, ranking: Row, models: Row) -> Row:
    name = record["name"]
    folds = validate(record, grades, ranking)
    choices, full = _direct(record, grades["scores"], folds)
    fixed, trials = [], {}
    sizes = {"answers": 100, "adaptive": 100}
    if name in ("2wikimultihopqa", "musique"):
        sizes["effect"] = 400 if name == "2wikimultihopqa" else 100
    check(models.keys() == sizes.keys(), "Missing comparison")
    for stage, n in sizes.items():
        data = models[stage]
        label = "B" if stage == "adaptive" else "S"
        calls = [r for r in data["rows"] if r["arm"] == label]
        check(len(calls) == n and data["source"] == name, "Wrong model")
        for r in calls:
            score.verify(r, with_clips=stage == "answers")
            key = r["id"]
            check(record["samples"][key]["prompt"] == r["prompt_sha256"], "Different context")
            for table in choices.values():
                if key in table and name != "musique":
                    check(table[key]["reference_sha256"] == r["reference_sha256"],
                          "Different answer target")
        trials[stage] = _measure(calls, choices, folds)
        fixed.extend(calls)
    check([r["id"] for r in fixed] == sorted(folds)[:len(fixed)], "Wrong case sequence")
    return {"direct": full, "groups": trials, **_measure(fixed, choices, folds)}
