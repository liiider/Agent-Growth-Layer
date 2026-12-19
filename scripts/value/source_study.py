"""Find the actual turn in independent histories, then release only positions and costs."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, verify
from benchmark.protocol import check, hash_value
from scripts.value import ranking, source_scores, source_turns
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit, fold_map
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh

SOURCE = "longmemeval"
META = {"protocol": "source-turns-1", "trees": ranking.TREES,
        "parameters": ranking.PARAMS, "libraries": ranking.PACKAGES}


def truth(row: Row) -> list[int]:
    messages = [m for session in row["haystack_sessions"] for m in session]
    return [i for i, m in enumerate(messages) if m.get("has_answer") is True]


def record(row: Row, fold: int) -> Row:
    sessions = row["haystack_sessions"]
    messages = [m for s in sessions for m in s]
    marked = truth(row)
    count = sum(any(m.get("has_answer") is True for m in s) for s in sessions)
    return {
        "n": len(messages), "category": row["question_type"], "fold": fold, "gold": marked,
        "user_marks": sum(messages[i]["role"] == "user" for i in marked),
        "different": count != len(set(row["answer_session_ids"])),
    }


def _sizes(row: Row, orders: Row) -> dict[str, int]:
    dates = zip(row["haystack_dates"], row["haystack_sessions"], strict=True)
    costs = [len(f"{date} {m['role']}: {m['content']}\n\n".encode())
             for date, session in dates for m in session]
    return {str(i): costs[i] for order in orders.values() for i in order}


def _fit(
    signals: list[source_turns.Signals], rows: list[Row], orders: list[Row], arm: str,
) -> list[Row]:
    pools = [s.pool(arm) for s in signals]
    logs = []
    for held in range(5):
        single, team, _, _ = crossfit(held)
        teachers = (single,) if arm == "P" else team
        old = [ranking.Entry(pool, frozenset(r["gold"]), r["fold"])
               for pool, r in zip(pools, rows, strict=True) if r["fold"] in teachers]
        readers = [i for i, r in enumerate(rows) if r["fold"] == held]
        predictions, log = ranking.learn(old, [pools[i] for i in readers])
        for i, order in zip(readers, predictions, strict=True):
            orders[i][arm] = order
        logs.append({**log, "held": held, "training": list(teachers), "arm": arm})
    return logs


def capture(root: Path, prior: Row) -> Row:
    digests = verify(root, SOURCE)
    check(digests == prior["sha256"], "Wrong sources")
    items = json.loads((root / FILES[SOURCE][0]).read_bytes())
    items = [x for x in items if not x["question_id"].endswith("_abs")]
    start = perf_counter_ns()
    groups = [hash_value(re.findall(r"[^\W_]+", x["question"].lower())) for x in items]
    splits = fold_map(groups)
    rows = [record(x, splits[g]) for x, g in zip(items, groups, strict=True)]
    signals = [source_turns.describe(source_turns.visible(x)) for x in items]
    orders: list[Row] = [dict(s.fixed) for s in signals]
    prepared = elapsed(start)
    print("source inputs complete", len(rows), flush=True)
    reports = []
    for arm in "LJPT":
        reports.extend(_fit(signals, rows, orders, arm))
        print("all five folds complete", arm, flush=True)
    for x, r, o in zip(items, rows, orders, strict=True):
        r.update(orders=o, sizes=_sizes(x, o))
    return {"meta": META, "sha256": digests, "preparation_us": prepared,
            "models": reports, "rows": rows}


def replay(data: Row, prior: Row) -> Row:
    rows = data["rows"]
    check(data["meta"] == META and data["sha256"] == prior["sha256"]
          and data["preparation_us"] > 0 and len(rows) == len(prior["rows"]) == 470
          and all(r["fold"] == p["fold"] for r, p in zip(rows, prior["rows"], strict=True)),
          "Wrong inputs or folds")
    check(len(data["models"]) == 20, "Missing model")
    for i, m in enumerate(data["models"]):
        arm, held = "LJPT"[i // 5], i % 5
        single, team, _, _ = crossfit(held)
        teachers = [single] if arm == "P" else list(team)
        prior_rows = [r for r in rows if r["fold"] in teachers]
        check(m["arm"] == arm and m["held"] == held and m["training"] == teachers
              and m["training_us"] > 0 and m["prediction_us"] > 0
              and re.fullmatch("[0-9a-f]{64}", m["artifact"]) is not None
              and m["samples"] == sum(r["n"] for r in prior_rows)
              and m["relevant"] == sum(len(r["gold"]) for r in prior_rows)
              and m["candidates_scored"] == sum(r["n"] for r in rows if r["fold"] == held),
              "Wrong teacher or recipient")
    result = source_scores.summarize(rows)
    check((result["available"], result["marked"], result["users"]) == (231606, 886, 832)
          and result["groups"]["different_count"]["n"] == 32, "Wrong turn marks")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    prior = json.loads((RESULTS / "ranking.json").read_bytes())["studies"][SOURCE]
    report = capture(args.root, prior)
    report["summary"] = replay(report, prior)
    save(fresh(args.out) / "source-turns.json", report)


if __name__ == "__main__":
    main()
