"""Recount the live replay, including alternate approved roles and all model fallbacks."""

from collections import defaultdict
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as metrics
from scripts.value import service_book as books
from scripts.value.answers import META as GENERATION
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI

ARMS = "BEG"
META = {"generation": GENERATION, "trial": "service-order-1", "source": WIKI}
GUARDS = {"before": "unavailable", "high": "restricted",
          "denied": "restricted", "absent": "unknown"}


def order(key: str) -> list[str]:
    return sorted(ARMS, key=lambda k: hash_value([META["trial"], key, k]))


def roster(inputs: Row, marks: Row) -> Row:
    check(hash_value(inputs) == marks["lock"], "Different comparison records")
    return books.design(inputs["plans"], inputs["history"], inputs["trials"]["main"],
                        marks["scores"]["main"])


def compare(before: list[Row], after: list[Row]) -> Row:
    pairs = list(zip(before, after, strict=True))
    same = [(a, b) for a, b in pairs if not a["side"] and not b["side"]]
    gained = sum(b["exact"] and not a["exact"] for a, b in pairs)
    lost = sum(a["exact"] and not b["exact"] for a, b in pairs)
    delta_f1 = fmean(map(metrics._f1, after)) - fmean(map(metrics._f1, before))
    t0, t1 = (sum(r["elapsed_us"] for r in g) for g in (before, after))
    i0, i1 = (sum(r["input_tokens"] for r in g) for g in (before, after))
    return {
        "gained": gained, "lost": lost, "double_harm": gained - 2 * lost,
        "shared_fallback": len(same),
        "unstable": sum(a["answer_sha256"] != b["answer_sha256"] for a, b in same),
        "delta_f1": delta_f1, "input_saved": 1 - i1 / i0 if i0 else None,
        "ratio": t0 / t1, "wall_saved": 1 - t1 / t0, "double": 2 * t1 <= t0,
        "faster": (delta_f1 >= 0 and gained >= 2 * lost and i0 > 0 and 10 * i1 <= 7 * i0
                   and 4 * t1 <= 3 * t0),
    }


def summary(groups: dict[str, list[Row]]) -> Row:
    stats = {}
    for k, rows in groups.items():
        stats[k] = {
            **metrics.summarize(rows, with_clips=False),
            "served": sum(bool(r["side"]) for r in rows),
            "model_us": sum(r["model_us"] for r in rows),
            "served_exact": sum(r["exact"] for r in rows if r["side"]),
        }
    return {"count": len(groups["B"]), "arms": stats, "vs": {
        "B": compare(groups["B"], groups["G"]), "E": compare(groups["E"], groups["G"]),
        "expert_vs_B": compare(groups["B"], groups["E"]),
    }}


def _check_delivery(item: Row, side: str | None, task: Row, options: Row) -> None:
    check(item["side"] == side and item["prompt_sha256"] == task["prompt"]
          and item["passages"] == 5
          and type(item["elapsed_us"]) is int and type(item["model_us"]) is int
          and item["elapsed_us"] > 0 and item["elapsed_us"] >= item["model_us"],
          "Different choice, prompt or time")
    if side is None:
        metrics.verify(item, with_clips=False)
        check(item["model_us"] > 0, "No measurement for a model call")
        return
    check(item["finish"] == "direct" and not item["model_us"] and item["input_tokens"] == 0
          and item["output_tokens"] == 0 and task["options"][side] == item["prediction_sha256"]
          and all(item[k] == v for k, v in options[task["id"]][side].items()),
          "Direct choice does not match the sealed title")


def _audit(proofs: Row, rules: Row, receipts: Row) -> None:
    check(proofs.keys() == rules.keys(), "Missing standard")
    for key, proof in proofs.items():
        check(proof["rules"] == hash_value(rules[key]) and proof["guards"] == GUARDS
              and proof["blocked"] is True and proof["withdrawn"] is True
              and all(proof[k] for k in ("review_id", "exam_id", "skill_id", "version"))
              and len(set(proof["sources"])) == len(rules[key]["evidence"])
              and proof["setup_us"] > 0 and proof["withdraw_us"] > 0
              and all(proof[k] == receipts[key][k] for k in ("suggested", "unknown")),
              "Mismatched receipts or review")


def replay(data: Row, plans: Row, grades: Row, rules: Row) -> Row:
    check(data["meta"] == META and rules == roster(plans, grades)
          and data["roster"] == hash_value(rules), "Different service configuration")
    proofs = data["publications"]
    receipts = {k: {"suggested": [], "unknown": []} for k in rules}
    groups = {s: defaultdict(list) for s in ("all", "eligible", "outside")}
    expected = [(row, k) for row in plans["trials"]["next"] for k in order(row["id"])]
    check(len(data["rows"]) == len(expected) == 600, "Missing service results")
    references: dict[str, tuple[str, int]] = {}
    for item, (task, arm) in zip(data["rows"], expected, strict=True):
        key, workflow = task["id"], task.get("workflow")
        pair = item["reference_sha256"], item["reference"]
        check(item["arm"] == arm and key == item["id"] and references.setdefault(key, pair) == pair,
              "Unpaired result")
        eligible = workflow in rules and task["role"] in rules[workflow]["roles"]
        side = task.get("expert") if arm == "E" else None
        reason = revision = None
        if arm == "G" and workflow in rules:
            reason = "restricted"
            if eligible:
                rule = rules[workflow]
                side = rule["table"].get(task["signs"].get(rule["field"]))
                reason = "matched" if side else "unknown"
                receipts[workflow]["suggested" if side else "unknown"].append(key)
                revision = proofs[workflow]["revision"]
        check(reason == item["reason"] and revision == item["revision"], "Wrong eligibility")
        _check_delivery(item, side, task, grades["scores"]["next"])
        groups["all"][arm].append(item)
        groups["eligible" if eligible else "outside"][arm].append(item)
    _audit(proofs, rules, receipts)
    return {**{k: summary(g) for k, g in groups.items()},
            "models": sum(not r["side"] for r in data["rows"]),
            "approved": len(rules), "blocked": sum(v["blocked"] for v in proofs.values()),
            "contributions": sum(len(r["evidence"]) for r in rules.values()),
            "exams": sum(len(r["tests"]) for r in rules.values()),
            "setup_us": sum(p["setup_us"] for p in proofs.values()),
            "withdraw_us": sum(p["withdraw_us"] for p in proofs.values())}
