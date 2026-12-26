"""Select one budget per workflow fold and audit all resulting evidence counts."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from benchmark.datasets import FILES, batches, verify
from benchmark.protocol import check, hash_value
from scripts.value.answer_sources import SAMPLE_SIZE, identity, select
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.team import fresh

PROTOCOL = "calibrated-cost-1"
Hit = tuple[int, int, int]


def _hit(row: Row, arm: str, budget: int) -> Hit:
    positions = row["calibration_team"] if arm == "calibration" else row["positions"][arm]
    check(positions == sorted(set(positions)) and len(positions) <= row["available"]
          and row["available"] <= row["needed"] and row["needed"] > 0
          and all(type(p) is int and 1 <= p <= 10 for p in positions), "Invalid positions")
    return sum(p <= budget for p in positions), row["needed"], budget


def stats(rows: list[Hit]) -> Row:
    return {"all": fmean(n == total for n, total, _ in rows),
            "recall": fmean(n / total for n, total, _ in rows),
            "documents": sum(k for _, _, k in rows)}


def plan(rows: list[Row], held: int, fixed: str) -> Row:
    _, _, validation, _ = crossfit(held)
    subset = [r for r in rows if r["fold"] == validation]
    fixed_curve = [stats([_hit(r, fixed, k) for r in subset]) for k in range(1, 6)]
    team_curve = [stats([_hit(r, "calibration", k) for r in subset]) for k in range(1, 5)]
    reference = fixed_curve[-1]

    def matches(item: Row, margin: float) -> bool:
        return (item["all"] + 1e-12 >= reference["all"] + margin
                and item["recall"] >= reference["recall"])

    b = next(i for i, r in enumerate(fixed_curve, 1) if matches(r, 0))
    k = next((i for i, r in enumerate(team_curve, 1) if matches(r, 0.02)), None)
    return {"assessment": held, "calibration": validation, "fixed": fixed,
            "baseline": b, "candidate": k, "reference": fixed_curve, "team": team_curve}


def paired(base: list[Hit], other: list[Hit]) -> Row:
    pairs = [(a == ac, b == bc) for (a, ac, _), (b, bc, _) in zip(base, other, strict=True)]
    return {"gained": sum(not a and b for a, b in pairs),
            "lost": sum(a and not b for a, b in pairs)}


def assess(rows: list[Row], selection: list[Row]) -> Row:
    plans = [plan(rows, held, selection[held]["fixed"]) for held in range(FOLDS)]
    hits: dict[str, list[Hit]] = {k: [] for k in "BDLS"}
    for row in rows:
        rule = plans[row["fold"]]
        base = _hit(row, rule["fixed"], rule["baseline"])
        k = rule["candidate"]
        hits["B"].append(base)
        hits["D"].append(_hit(row, "team", k) if k else base)
        hits["L"].append(_hit(row, rule["fixed"], k) if k else base)
        hits["S"].append(_hit(row, rule["fixed"], 5))
    scores = {key: stats(values) for key, values in hits.items()}
    return {"plans": plans, "proposed": sum(p["candidate"] is not None for p in plans),
            "total": len(rows), "arms": scores,
            "vs": {k: paired(hits[k], hits["D"]) for k in "BLS"},
            "evidence_preserved": all(scores["D"][k] >= scores["B"][k] for k in ("all", "recall"))}


def link(
    root: Path, name: str, original: Row, *, offset: int = 0, count: int = SAMPLE_SIZE,
) -> list[Row]:
    check(verify(root, name) == original["studies"][name]["sha256"], "Unexpected files")
    labels = [case.id for _, cases in batches(root, name) for case in cases if not case.skip]
    index = {key: i for i, key in enumerate(labels)}
    check(len(labels) == len(original["studies"][name]["rows"]), "Different coverage")
    return [{"id": identity(name, key), "index": index[key]}
            for key in select(name, labels, offset=offset, count=count)]


def replay(payload: Row, original: Row, controls: Row) -> Row:
    check(payload["protocol"] == PROTOCOL and payload["ranking"] == hash_value(original)
          and set(payload["link"]) == set(FILES), "Wrong inputs")
    results = {}
    for name, links in payload["link"].items():
        rows = original["studies"][name]["rows"]
        selection = original["summary"][name]["selection"]
        summary = assess(rows, selection)
        ids, indices = [x["id"] for x in links], [x["index"] for x in links]
        check(hash_value(ids) == controls["studies"][name]["selected"]
              and len(set(indices)) == len(indices) == SAMPLE_SIZE
              and all(type(i) is int and 0 <= i < len(rows) for i in indices), "Bad sample")
        plans = [summary["plans"][rows[i]["fold"]] for i in indices]
        predicted = sum(p["candidate"] is not None for p in plans)
        extra = sum(p["candidate"] is None and p["baseline"] < 5 for p in plans)
        results[name] = {**summary, "folds": [rows[i]["fold"] for i in indices],
                         "shortened": predicted, "extra": extra, "calls": predicted * 5 + extra}
    return results


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original = baseline()
    controls = json.loads((RESULTS / "robustness.json").read_bytes())
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        payload = {"protocol": PROTOCOL, "ranking": hash_value(original),
                   "link": {k: link(args.root, k, original) for k in FILES}}
        payload["summary"] = replay(payload, original, controls)
        save(folder / "budgets.json", payload)
    result = replay(payload, original, controls)
    check(result == payload["summary"], "Changed budget")
    for source, item in result.items():
        print(source, item["calls"], [(p["baseline"], p["candidate"]) for p in item["plans"]],
              item["arms"]["D"], item["vs"]["B"], item["evidence_preserved"])


if __name__ == "__main__":
    main()
