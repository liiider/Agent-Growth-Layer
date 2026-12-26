"""Choose one existing source policy based on the new question and past citations."""

import argparse
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, verify
from benchmark.protocol import check, hash_value
from scripts.value import source_scores
from scripts.value.candidates import TOKEN
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.robust_study import RESULTS, save
from scripts.value.source_study import SOURCE
from scripts.value.source_turns import OTHER, REQUEST
from scripts.value.team import elapsed, fresh

STUDY = "which-speaker-1"
ARMS = ("K", "V", "W", "P1", "D")
EXISTING = tuple(source_scores.ARMS)


def target(row: Row, arm: str) -> str | None:
    if arm == "W":
        return "U" if len(row["gold"]) == row["user_marks"] else "B"
    check(arm in ("D", "P1"), "Wrong history policy")
    winners = [k for k in "BU" if set(row["gold"]) <= set(row["orders"][k][:5])]
    return winners[0] if len(winners) == 1 else None


def terms(text: str) -> tuple[str, ...]:
    words = TOKEN.findall(text.lower())
    return tuple(sorted(set(words) | {a + " " + b for a, b in pairwise(words)}))


@dataclass(frozen=True)
class Selector:
    default: float
    weights: dict[str, float]

    def decide(self, text: str) -> str:
        delta = self.default + math.fsum(self.weights.get(t, 0.0) for t in terms(text))
        return "B" if delta > 0 else "U"


def fit(history: list[tuple[str, str]]) -> Selector:
    counts = Counter(label for _, label in history)
    check(set(counts) <= {"B", "U"}, "Unknown choice in history")
    if not counts["U"] or not counts["B"]:
        return Selector(1.0 if counts["B"] else -1.0, {})
    freq = {k: Counter(t for q, label in history if label == k for t in terms(q)) for k in "BU"}
    vocab = sorted(set(freq["B"]) | set(freq["U"]))
    den = {k: freq[k].total() + len(vocab) for k in "BU"}

    def weight(t: str) -> float:
        return math.log((freq["B"][t] + 1) * den["U"] / ((freq["U"][t] + 1) * den["B"]))

    return Selector(math.log(counts["B"] / counts["U"]), {t: weight(t) for t in vocab})


def _labels(rows: list[Row], fold: int, arm: str) -> list[tuple[int, str]]:
    single, teachers, _, _ = crossfit(fold)
    use = (single,) if arm == "P1" else teachers
    return [(i, label) for i, row in enumerate(rows)
            if row["fold"] in use and (label := target(row, arm)) is not None]


def build(rows: list[Row], questions: list[str]) -> Row:
    check(len(rows) == len(questions) and all(q.strip() for q in questions), "Missing questions")
    routes = [{"K": "B" if REQUEST.search(q) else "U", "V": "B" if OTHER.search(q) else "U"}
              for q in questions]
    fits = []
    for f in range(5):
        for k in ARMS[2:]:
            start = perf_counter_ns()
            labels = _labels(rows, f, k)
            model = fit([(questions[i], label) for i, label in labels])
            train = elapsed(start)
            start = perf_counter_ns()
            for i, r in enumerate(rows):
                if r["fold"] == f:
                    routes[i][k] = model.decide(questions[i])
            predict = elapsed(start)
            fits.append({
                "arm": k, "held": f, "selected": len(labels), "labels": hash_value(labels),
                "features": len(model.weights),
                "artifact": hash_value([model.default, model.weights]),
                "training_us": train, "prediction_us": predict,
            })
    return {"routes": routes, "fits": fits}


def compare(rows: list[Row], log: Row) -> Row:
    check(len(log["fits"]) == 15 and len(log["routes"]) == len(rows), "Bad run size")
    for i, item in enumerate(log["fits"]):
        f, k = i // 3, ARMS[i % 3 + 2]
        labels = _labels(rows, f, k)
        check(item["arm"] == k and item["held"] == f and item["selected"] == len(labels)
              and item["labels"] == hash_value(labels) and item["features"] >= 0
              and re.fullmatch("[0-9a-f]{64}", item["artifact"]) is not None
              and item["training_us"] > 0 and item["prediction_us"] > 0, "Bad training history")
    paired = []
    for record, route in zip(rows, log["routes"], strict=True):
        check(set(route) == set(ARMS) and set(route.values()) <= {"B", "U"}, "Unknown route")
        orders = record["orders"]
        paired.append(dict(record, orders={**orders, **{k: orders[v] for k, v in route.items()}}))
    result = source_scores.summarize(paired, EXISTING + ARMS)
    retained = {k: sum(v["selected"] for v in log["fits"] if v["arm"] == k) for k in ARMS[2:]}
    top = {k: r["5"] for k, r in result["arms"].items()}
    best = min(("K", "V"), key=lambda k: (-top[k]["all"], -top[k]["recall"], top[k]["bytes"], k))
    simple = (top["D"]["all"] >= top["T"]["all"] and top["D"]["recall"] >= top["T"]["recall"]
              and sum(n >= 0 for n in result["pairs"]["T"]["folds"]) >= 4
              and 2 * retained["D"] <= retained["W"])
    return {
        **result, "examples": retained, "simple": simple, "best_rule": best,
        "learning": result["pairs"][best]["passed"] or result["budgets"][best]["passed"],
        "chose_b": {k: sum(r[k] == "B" for r in log["routes"]) for k in ARMS},
    }


def replay(trial: Row, base: Row) -> Row:
    check(trial["protocol"] == STUDY and trial["source"] == hash_value(base), "Input mismatch")
    return compare(base["rows"], trial)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    base = json.loads((RESULTS / "source-turns.json").read_bytes())
    check(verify(args.root, SOURCE) == base["sha256"], "Different public sources")
    data = json.loads((args.root / FILES[SOURCE][0]).read_bytes())
    questions = [x["question"] for x in data if not x["question_id"].endswith("_abs")]
    trial = build(base["rows"], questions)
    trial.update(protocol=STUDY, source=hash_value(base))
    trial["summary"] = replay(trial, base)
    save(fresh(args.out) / "source-choice.json", trial)


if __name__ == "__main__":
    main()
