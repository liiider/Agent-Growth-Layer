"""Check which tasks a team might send back for new evidence, without authorizing access."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import adaptive, adaptive_study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.team import fresh

PROTOCOL = "gap-check-1"
FIXED = ("sample", "first", "second", "sum", "difference")
NEIGHBORS = 15


@dataclass(frozen=True)
class Signal:
    index: int
    tie: str
    vector: tuple[int, ...]

    def priority(self, method: str) -> int:
        total = sum(self.vector[:5])
        return {"sample": 0, "first": -self.vector[0], "second": -self.vector[1],
                "sum": -total, "difference": total - sum(self.vector[5:])}[method]


def signal(name: str, index: int, row: Row) -> Signal:
    check(row.keys() == {"T", "S"} and all(
        isinstance(v, list) and len(v) <= 5 and all(type(n) is int and 0 <= n <= 1000 for n in v)
        for v in row.values()
    ) and row["T"] == sorted(row["T"], reverse=True), "Expected only two score lists")
    vector = tuple(n for k in "TS" for n in row[k] + [0] * (5 - len(row[k])))
    return Signal(index, hash_value([PROTOCOL, name, index]), vector)


def select(
    history: list[Signal], missing: set[int], tasks: list[Signal],
) -> tuple[str, dict[str, list[int]]]:
    keys = {v.index for v in history}
    check(len(keys) == len(history) >= NEIGHBORS and missing <= keys
          and len({v.index for v in tasks} | keys) == len(history) + len(tasks),
          "Unverified labels, missing records or overlapping tasks")

    def simple(rows: list[Signal], method: str) -> list[int]:
        ordered = sorted(rows, key=lambda v: (-v.priority(method), v.tie))
        return [v.index for v in ordered[:len(rows) // 5]]

    def hits(task: Signal) -> int:
        def distance(record: Signal) -> tuple[int, str]:
            pairs = zip(task.vector, record.vector, strict=True)
            return sum(abs(a - b) for a, b in pairs), record.tie

        near = sorted(history, key=distance)[:NEIGHBORS]
        return sum(v.index in missing for v in near)

    chosen = max(FIXED, key=lambda k: len(missing.intersection(simple(history, k))))
    picks = {k: simple(tasks, k) for k in FIXED}
    picks["calibrated"] = picks[chosen]
    ranked = sorted(tasks, key=lambda v: (-hits(v), v.tie))
    picks["near"] = [v.index for v in ranked[:len(tasks) // 5]]
    return chosen, picks


def _indices(folds: list[Row], arm: str) -> set[int]:
    ids = [i for f in folds for i in f["picks"][arm]]
    check(len(ids) == len(set(ids)), "Repeated review")
    return set(ids)


def _outside(row: Row) -> bool:
    return row["available"] < row["needed"]


def evaluate(name: str, source: Row, data: list[Row]) -> Row:
    folds = []
    budget = 0
    for held in range(FOLDS):
        valid = crossfit(held)[2]
        history, tasks, labels = [], [], set()
        for i, row, scores in adaptive._predictions(source, data, held):
            item = signal(name, i, scores)
            if row["fold"] == valid:
                history.append(item)
                if _outside(row):
                    labels.add(i)
            else:
                tasks.append(item)
        chosen, picks = select(history, labels, tasks)
        budget += len(tasks) // 5
        folds.append({"calibration": valid, "choice": chosen, "picks": picks})

    missing = {i for i, r in enumerate(source["rows"]) if _outside(r)}
    arms = {}
    for method in (*FIXED, "calibrated", "near"):
        ids = _indices(folds, method)
        check(len(ids) == budget > 0, "Wrong number of reviews")
        found = len(ids & missing)
        arms[method] = {
            "found": found, "false": budget - found, "missed": len(missing) - found,
            "precision": found / budget, "recall": found / len(missing) if missing else None,
        }
    near, control = (_indices(folds, arm) & missing for arm in ("near", "calibrated"))
    best = max(FIXED, key=lambda k: arms[k]["found"])
    reference = max(arms[best]["found"], len(control))
    return {"count": len(source["rows"]), "folds": folds, "limit": budget, "missing": len(missing),
            "arms": arms, "best_simple": best, "gained": len(near - control),
            "lost": len(control - near), "signal": bool(missing) and len(near) * 3 >= len(missing)
            and (len(near) - reference) * 100 >= 5 * budget}


def cross(trial: Row, source: Row, links: list[Row], rows: list[Row]) -> Row:
    answers = [r for r in rows if r["arm"] == "D"]
    check([r["id"] for r in links] == [r["id"] for r in answers]
          and len({r["index"] for r in links}) == len(links), "Different short-answer sample")
    result = {}
    for method in ("near", "calibrated"):
        keep = _indices(trial["folds"], method)
        pairs = [(r["index"], a) for r, a in zip(links, answers, strict=True)
                 if r["index"] in keep]
        result[method] = {
            "reviewed": len(pairs),
            "outside": sum(_outside(source["rows"][i]) for i, _ in pairs),
            "exact": sum(a["exact"] for _, a in pairs),
            "unanswered": sum(a["abstained"] for _, a in pairs),
            "unmatched_answer": sum(not (a["exact"] or a["abstained"]) for _, a in pairs),
        }
    return result


def study(ranking: Row, scores: Row) -> Row:
    check(scores["ranking"] == hash_value(ranking)
          and scores["summary"] == adaptive_study.replay(scores, ranking), "Changed scores")
    rows = {name: evaluate(name, ranking["studies"][name], scores["studies"][name]["folds"])
            for name in FILES}
    return {"protocol": PROTOCOL, "scores": hash_value(scores), "summary": rows}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    scores = json.loads((RESULTS / "adaptive.json").read_bytes())
    result = study(baseline(), scores)
    folder = fresh(args.out)
    save(folder / "gaps.json", result)
    print("Capture", folder.name)
    for k, v in result["summary"].items():
        print(k, v["limit"], v["missing"], v["signal"])


if __name__ == "__main__":
    main()
