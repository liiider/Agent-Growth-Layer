"""Measure answer quality after selection, keeping model calls and preparation separate."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as metrics
from scripts.value import answers, context_sources, context_study, context_units, folds
from scripts.value.decisions import Row
from scripts.value.local_answers import inspect_calls
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.strong import recipient
from scripts.value.team import fresh

META = {"protocol": context_study.PROTOCOL, "reader": answers.META}


def order(name: str, key: str) -> list[str]:
    names = context_study.arms(name)
    return sorted(names, key=lambda arm: hash_value([META["protocol"], key, arm]))


def schedule(name: str, items: list[Row]) -> Iterator[answers.Request]:
    for item in items:
        for arm in order(name, item["id"]):
            yield (item["id"], arm), answers.render(item, arm)


def grade(
    name: str, items: list[Row], truth: Row, details: list[Row], calls: list[Row],
) -> list[Row]:
    refs = {key: obs["references"] for key, obs in truth.items()}
    rows = {d["id"]: d for d in details}
    check(rows.keys() == refs.keys() == {r["id"] for r in items}, "Incomplete answer key")
    output = []
    for request, call in zip(schedule(name, items), calls, strict=True):
        key, arm = request[0]
        output.append({
            **answers.mark(request, call, refs), "passages": rows[key]["lengths"][arm],
            "positive": truth[key]["positive"], "needed": truth[key]["needed"],
        })
    return output


def saved(a: Row, b: Row) -> bool:
    return (
        b["em"] + 0.01 + 1e-12 >= a["em"] and b["f1"] + 0.01 + 1e-12 >= a["f1"]
        and 10 * b["input_tokens"] <= 7 * a["input_tokens"]
        and 4 * b["elapsed_us"] <= 3 * a["elapsed_us"]
    )


def better(a: Row, b: Row) -> bool:
    return (
        b["em"] + 1e-12 >= a["em"] + 0.03 and b["f1"] >= a["f1"]
        and 100 * b["input_tokens"] <= 105 * a["input_tokens"]
        and 10 * b["elapsed_us"] <= 11 * a["elapsed_us"]
    )


def _summary(records: dict[str, list[Row]], items: list[Row]) -> Row:
    arms = {}
    for k, rows in records.items():
        arms[k] = {
            **metrics.summarize(rows, with_clips=False),
            "selection_us": sum(d["cut"].get(k, {}).get("elapsed_us", 0) for d in items),
            "fallback": sum(d["cut"].get(k, {}).get("fallback", False) for d in items),
            "bytes": sum(d["bytes"][k] for d in items),
            "all_sources_touched": (
                None if k == "S" else sum(r["all_touched"] for r in rows)
            ),
        }
    pairs = {}
    groups = [v["fold"] for v in items]
    for k in arms.keys() - {"B"}:
        against = "BPH" if k == "W" else "BPHEW" if k == "C" else "B"
        pairs[k] = {}
        for a in against:
            left, right = records[a], records[k]
            changed = metrics.paired_changes(left, right)
            pairs[k][a] = {
                **changed, "net_double": changed["gained"] - 2 * changed["lost"],
                "folds": folds.compare(left, right, groups),
                "saved_tokens": 1 - arms[k]["input_tokens"] / arms[a]["input_tokens"],
                "saved_time": 1 - arms[k]["elapsed_us"] / arms[a]["elapsed_us"],
            }
    tests = {
        k: {"saved": saved(arms["B"], arms[k]),
            "learned": all(better(arms[a], arms[k]) for a in ("PH" if k == "W" else "PHE"))}
        for k in "WC"
    }
    return {"n": len(items), "calls": sum(map(len, records.values())),
            "arms": arms, "pairs": pairs, "tests": tests}


def checked(
    name: str, items: list[Row], rows: list[Row],
) -> dict[str, list[Row]]:
    grouped: dict[str, list[Row]] = {k: [] for k in context_study.arms(name)}
    check(len(items) == len({v["id"] for v in items}) > 0, "Duplicate or missing item")
    sequence = [(d, arm) for d in items for arm in order(name, d["id"])]
    supports = {}
    for (d, arm), row in zip(sequence, rows, strict=True):
        key = row["id"]
        check(key == d["id"] and row["arm"] == arm and row["passages"] == d["lengths"][arm]
              and row["prompt_sha256"] == d["prompts"][arm], "Changed prompt order")
        metrics.verify(row, with_clips=False)
        positive, needed = row["positive"], row["needed"]
        check(needed > 0 and len(positive) <= needed and positive == sorted(set(positive))
              and set(positive) <= set(d["docs"])
              and supports.setdefault(key, (positive, needed)) == (positive, needed),
              "Changed source support")
        kept = (set(range(row["passages"])) if arm not in context_units.CUTS else
                {d["docs"][i] for i in d["cut"][arm]["indices"]})
        grouped[arm].append({**row, "all_touched": len(kept.intersection(positive)) == needed})
    return grouped


def measure(name: str, details: list[Row], rows: list[Row]) -> Row:
    return _summary(checked(name, details, rows), details)


def replay(result: Row, plan: Row) -> Row:
    name = result["source"]
    check(name in FILES and result["meta"] == META and result["study"] == hash_value(plan),
          "Different reader or input release")
    return measure(name, plan["studies"][name]["rows"], result["rows"])


def aggregate(inputs: Row, trials: dict[str, Row], original: Row) -> Row:
    check(inputs["ranking"] == hash_value(original)
          and inputs["protocol"] == context_study.PROTOCOL
          and inputs["official"] == context_sources.COMMIT
          and inputs["studies"].keys() == trials.keys() == FILES.keys(), "Changed experiment")
    common = {arm: [] for arm in "BP" + context_units.CUTS}
    per_source, items = {}, []
    for name in FILES:
        study = inputs["studies"][name]
        context_study.validate(name, study, original)
        trial = trials[name]
        report = replay(trial, inputs)
        check(name == trial["source"] and report == trial["summary"], "Different per-source grade")
        per_source[name] = report
        items.extend(study["rows"])
        data = checked(name, study["rows"], trial["rows"])
        for arm in common:
            common[arm].extend(data[arm])
    pooled = _summary(common, items)
    costs: Row = {
        "local_retrieval_us": sum(s["costs"]["retrieval_us"] for s in inputs["studies"].values()),
        "extraction_us": sum(sum(s["costs"]["frames_us"].values())
                             for s in inputs["studies"].values()),
    }
    for key in ("answers", "evidence"):
        models = [t[key] for r in inputs["studies"].values() for t in r["training"].values()]
        costs[key] = {name: sum(v[name] for v in models)
                      for name in ("training_us", "prediction_us")}
    for k in "WC":
        wins = []
        clean = True
        for name, r in per_source.items():
            if r["tests"][k]["saved"]:
                wins.append(name)
            else:
                clean &= all(r["arms"][k][m] >= r["arms"]["B"][m] for m in ("em", "f1"))
        result = pooled["tests"][k]
        result["passed"] = result["saved"] and result["learned"] and len(wins) >= 3 and clean
        result["winning_sources"] = wins
        # Charge even the one-off training and all frame construction to the 500 requests.
        total = pooled["arms"][k].copy()
        total["elapsed_us"] += total["selection_us"] + costs["extraction_us"]
        total["elapsed_us"] += sum(costs["answers"].values())
        if k == "C":
            total["elapsed_us"] += sum(costs["evidence"].values())
        result["saved_with_preparation"] = saved(pooled["arms"]["B"], total)
        result["time_with_preparation"] = total["elapsed_us"]
    return {
        "calls": sum(g["calls"] for g in per_source.values()), "pooled": pooled,
        "per_source": {k: r["tests"] for k, r in per_source.items()}, "setup": costs,
    }


def _inputs(name: str, inputs: Path, plan: Row) -> list[Row]:
    study = plan["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", study["inputs"])
    for line, item in zip(study["rows"], items, strict=True):
        context_study.verify_item(name, line, item)
    return items


def inspect(name: str, inputs: Path, folder: Path, plan: Row, archive: Row) -> int:
    items = _inputs(name, inputs, plan)
    study = plan["studies"][name]
    truth = answers.verified(inputs / f"{name}-references.json", study["references"])
    refs = {k: r["references"] for k, r in truth.items()}
    calls = [json.loads(v) for v in (folder / "calls.jsonl").read_bytes().splitlines()]
    check(grade(name, items, truth, study["rows"], calls) == archive["rows"]
          and replay(archive, plan) == archive["summary"], "Changed context capture")
    return inspect_calls(schedule(name, items), calls, archive["rows"], refs)


def run(name: str, inputs: Path, runtime: Path, weights: Path, out: Path, plan: Row) -> None:
    items = _inputs(name, inputs, plan)
    folder = fresh(out / name)
    print("Read", name, folder.name, flush=True)
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        answers.record(schedule(name, items), lambda p: answers.complete(client, p), stream)
    study = plan["studies"][name]
    truth = answers.verified(inputs / f"{name}-references.json", study["references"])
    calls = [json.loads(row) for row in journal.read_bytes().splitlines()]
    result = {
        "meta": META, "source": name, "study": hash_value(plan),
        "rows": grade(name, items, truth, study["rows"], calls),
    }
    result["summary"] = replay(result, plan)
    save(folder / f"{name}-context.json", result)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--weights", type=Path, required=True)
    cli.add_argument("--source", choices=FILES, nargs="+", default=list(FILES))
    args = cli.parse_args()
    plan = json.loads((RESULTS / "context-read.json").read_bytes())
    source = baseline()
    check(plan["ranking"] == hash_value(source) and plan["official"] == context_sources.COMMIT
          and plan["protocol"] == META["protocol"], "Changed trial")
    for name in args.source:
        context_study.validate(name, plan["studies"][name], source)
        run(name, args.inputs, args.runtime, args.weights, args.out, plan)


if __name__ == "__main__":
    main()
