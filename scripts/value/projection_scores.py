"""Verify learned projections against fixed source positions, prior outcomes and reader costs."""

from collections import Counter

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as metrics
from scripts.value import answers, context_sources, folds, positive_study
from scripts.value import projection as p
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.positive_inputs import WIKI
from scripts.value.projection_inputs import PROTOCOL


def validate(plan: Row, grades: Row, keys: list[str], groups: list[int]) -> None:
    cases = plan["rows"]
    check(plan["protocol"] == PROTOCOL and len(cases) == len(grades) == 353
          and grades.keys() == {q["id"] for q in cases}
          and len(keys) == len(groups) == len(plan["prompts"]) == 1000
          and plan["prompts"].keys() == set(keys) and len({q["workflow"] for q in cases}) == 44,
          "Changed projection population")
    context_sources.validate(WIKI, plan["official"])
    for q in cases:
        i = q["index"]
        check(0 <= i < len(keys) and q["id"] == keys[i] and q["fold"] == groups[i]
              and set(q["signs"]) <= set(p.FIELDS)
              and set(q["signs"].values()) <= {"lt", "gt", "eq"}
              and q["heading"] + sum(q["bodies"]) == q["bytes"]
              and len(q["bodies"]) == 5 and len(set(q["open"]["own"])) == 2
              and set(q["open"]["own"]) <= set(q["open"]["link"]) <= set(range(5)),
              "Different article positions")
        target = grades[q["id"]]
        actual = []
        for k, side in enumerate(("left", "right", "neither")):
            mark = target["marks"][side]
            metrics.verify({
                **mark, "arm": "B", "elapsed_us": 1, "output_tokens": 1, "input_tokens": 1,
                "prompt_sha256": plan["prompts"][q["id"]], "finish": "stop", "passages": 0,
            }, with_clips=False)
            if side == "neither":
                check(mark["abstained"], "Invalid unknown label")
            else:
                check(mark["prediction_sha256"] == q["options"][k], "Changed title")
                if mark["exact"]:
                    actual.append(side)
        check(target["winner"] == (actual[0] if len(actual) == 1 else "neither"),
              "Unexpected recorded decision")
    for held in range(FOLDS):
        _, prior, _, _ = crossfit(held)
        known = {r["id"]: grades[r["id"]]["winner"] for r in cases if r["fold"] in prior}
        old = p.past(held, cases, known)
        small = p.past(held, cases, known, single=True)
        check(plan["history"][str(held)] == {
            "history": hash_value(known), "all": len(old), "single": len(small),
        }, "Different histories")
        for q in (r for r in cases if r["fold"] == held):
            _audit_one(q, old, small)


def _audit_one(q: Row, old: list[Row], small: list[Row]) -> None:
    key = q["workflow"]
    picks = p.select(old, key, q["signs"])
    picks["A"] = q["expert"]
    picks["P"] = p.decide(p.plan(small, key), q["signs"])
    check(picks == q["decisions"], "Choices do not follow the locked policy")
    for k in p.METHODS:
        field = None
        if k in "GPD":
            choice = p.plan(small if k == "P" else old, key, classifier=k == "D")
            field = choice.field
            access = q["open"][choice.path] if choice.path else []
        elif k == "A":
            access = list(range(5))
        else:
            access = q["open"]["link"] if any(t["workflow"] == key for t in old) else []
        actual = q["probes"][k]
        check(actual["policy"] == field and sorted(set(access)) == actual["opened"]
              and actual["bytes"] == q["heading"] + sum(q["bodies"][j] for j in access)
              and actual["elapsed_us"] > 0, "Different access pattern")


def apply(case: Row, arm: str, grades: Row, default: Row) -> Row:
    check(case["id"] == default["id"], "Unpaired fallback")
    side = case["decisions"][arm]
    probe = case["probes"][arm]
    if side is None:
        return {
            **default, "arm": arm, "direct": False, "opened": case["bytes"],
            "elapsed_us": default["elapsed_us"] + probe["elapsed_us"],
        }
    return {
        **grades["marks"][side], "id": case["id"], "arm": arm, "direct": True,
        "elapsed_us": probe["elapsed_us"], "opened": probe["bytes"],
        "prompt_sha256": hash_value([arm, side]), "input_tokens": 0, "output_tokens": 0,
        "finish": "stop", "passages": 0,
    }


def summarize(rows: list[Row]) -> Row:
    return {
        **metrics.summarize(rows, with_clips=False), "n": len(rows),
        "direct": sum(bool(r.get("direct")) for r in rows),
        "direct_correct": sum(bool(r.get("direct")) and r["exact"] for r in rows),
        "opened": sum(r.get("opened", 0) for r in rows),
    }


def threshold(a: Row, b: Row, change: list[int]) -> bool:
    cheaper = (a["input_tokens"] > 0 and b["input_tokens"] * 2 <= a["input_tokens"]
               and b["elapsed_us"] * 2 <= a["elapsed_us"] and b["em"] >= a["em"])
    better = b["em"] + 1e-12 >= a["em"] + 0.15 and b["input_tokens"] <= a["input_tokens"]
    return (
        (cheaper or better) and b["f1"] >= a["f1"] and b["direct"] > 0
        and 100 * b["direct_correct"] >= 95 * b["direct"]
        and sum(n >= 0 for n in change) >= 4
    )


def _vs(old: list[Row], new: list[Row], groups: list[int]) -> Row:
    a, b = summarize(old), summarize(new)
    changes = folds.compare(old, new, groups)
    delta = [r["delta"] for r in changes["folds"] if r["count"]]
    return {
        "passed": threshold(a, b, delta), "folds": delta,
        "saved_input": 1 - b["input_tokens"] / max(1, a["input_tokens"]),
        "saved_time": 1 - b["elapsed_us"] / a["elapsed_us"],
        "drop_one_delta": changes["drop_one_delta"], "delta": changes["delta"],
        **{k: v for k, v in metrics.paired_changes(old, new).items()
           if k in {"gained", "lost", "f1_gained", "f1_lost"}},
    }


def evaluated(cases: list[Row], defaults: Row, grades: Row) -> Row:
    bases = [{**defaults[q["id"]], "opened": q["bytes"]} for q in cases]
    sets = {
        k: [apply(q, k, grades[q["id"]], row) for q, row in zip(cases, bases, strict=True)]
        for k in p.METHODS
    }
    groups = [q["fold"] for q in cases]
    against = {k: _vs(v, sets["G"], groups) for k, v in {"B": bases, **sets}.items() if k != "G"}
    return {
        "arms": {k: summarize(v) for k, v in {"B": bases, **sets}.items()},
        "vs": against, "architecture": all(against[k]["passed"] for k in "NLD"),
    }


def _baseline(inputs: Row, raw: Row, common: Row) -> Row:
    reused = inputs["reused"]
    old = [r for r in common["rows"] if r["arm"] == "B"]
    check([r["id"] for r in old] == reused == sorted(inputs["prompts"])[800:900]
          and raw["reader"] == answers.META and len(raw["rows"]) == 900
          and [r["id"] for r in raw["rows"]] == sorted(set(inputs["prompts"]) - set(reused)),
          "Changed full reader sample")
    measured = {}
    for row in [*old, *raw["rows"]]:
        metrics.verify(row, with_clips=False)
        key = row["id"]
        check(row["arm"] == "B" and row["prompt_sha256"] == inputs["prompts"][key]
              and row["passages"] == 5, "Changed base prompt")
        measured[key] = row
    return measured


def replay(
    study: Row, raw: Row, common: Row, memory: Row, positive: Row, index: Row, keys: Row,
) -> Row:
    check(raw["study"] == hash_value(study) and common["source"] == WIKI,
          "Different projection study")
    groups = [r["fold"] for r in index["studies"][WIKI]["rows"]]
    cases, grades = study["rows"], raw["grades"]
    validate(study, grades, keys["keys"], groups)
    base = _baseline(study, raw, common)
    main = evaluated(cases, base, grades)
    extra = [r for k, r in base.items() if k not in grades]
    all_rows = [apply(q, "G", grades[q["id"]], base[q["id"]]) for q in cases] + extra
    native = [base[r["id"]] for r in all_rows]
    by_id = dict(zip(keys["keys"], groups, strict=True))
    whole = {
        "direct": summarize(all_rows), "base": summarize(native),
        "vs": _vs(native, all_rows, [by_id[r["id"]] for r in all_rows]),
    }
    check(positive["study"] == hash_value(memory)
          and all(grades[k] == v for k, v in positive["grades"].items()), "Changed shared cases")
    partners = positive_study.paired(memory["rows"], positive["grades"], positive["calls"])
    combined = {}
    for k in "MLN":
        mix = {**base, **{q[k]["id"]: q[k] for q in partners}}
        report = evaluated(cases, mix, grades)
        combined[k] = {"before": report["arms"]["B"], "after": report["arms"]["G"],
                       "vs": report["vs"]["B"]}
    fields = Counter(r["probes"]["G"]["policy"] or "none" for r in cases)
    direct = Counter()
    correct = Counter()
    for r in cases:
        if side := r["decisions"]["G"]:
            key = r["probes"]["G"]["policy"]
            direct[key] += 1
            correct[key] += grades[r["id"]]["marks"][side]["exact"]
    return {
        "calls": len(raw["rows"]), "main": main, "combined": combined, "whole": whole,
        "fields": dict(fields), "direct": dict(direct), "correct": dict(correct),
    }
