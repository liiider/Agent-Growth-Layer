"""Recover full input lengths and server timings for sequential, one-token V2 trials."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from benchmark import calibration
from scripts.calibration_archive import Record, pack, restore

Call = list[int | float]


def parse_log(text: str) -> list[Call]:
    # Use only the numeric records. Never archive model-server logs or machine paths.
    prefix = r"task (\d+) \|\s+"
    timing = r"\s*=\s*([\d.]+) ms /\s+(\d+) tokens"
    prompt = re.findall(prefix + "prompt eval time" + timing, text)
    total = re.findall(prefix + "total time" + timing, text)
    release = re.findall(prefix + r"stop processing: n_tokens = (\d+), truncated = (\d+)", text)
    calls = []
    previous = -1
    for (p, _, n), (t, ms, count), (end, tokens, cut) in zip(prompt, total, release, strict=True):
        if (
            p != t
            or p != end
            or int(p) <= previous
            or n != tokens
            or int(count) != int(tokens) + 1
            or cut != "0"
        ):
            raise ValueError("Unexpected task order, truncation or token usage.")
        previous = int(p)
        calls.append([previous, int(n), float(ms)])
    if not calls:
        raise ValueError("No timing records found.")
    return calls


def order(trials: list[Record]) -> str:
    arms = []
    for row in trials:
        prefix = f"{row['id']}/{row['index']}/{row['order']}/"
        expected = sorted(calibration.ARMS, key=lambda arm: calibration.digest(prefix + arm))
        if list(row["arms"]) != expected:
            raise ValueError("Expected the invocation order from the frozen collector.")
        arms.extend(expected)
    return "".join(arms)


def summarize_cost(arms: str, calls: list[Call]) -> Record:
    groups: dict[str, list[Call]] = {arm: [] for arm in calibration.ARMS}
    previous = -1
    for arm, call in zip(arms, calls, strict=True):
        task, count, ms = call
        if (
            type(task) is not int
            or task <= previous
            or type(count) is not int
            or count <= 0
            or not math.isfinite(ms)
            or ms <= 0
        ):
            raise ValueError("Bad inference timing record.")
        previous = task
        groups[arm].append(call)
    result = {}
    for arm, rows in groups.items():
        if not rows or len(rows) * len(groups) != len(arms):
            raise ValueError("Incomplete set of decisions.")
        times = sorted(r[2] for r in rows)
        sizes = sorted(r[1] for r in rows)
        result[arm] = {
            "calls": len(rows),
            "input_tokens": sum(sizes),
            "output_tokens": len(rows),
            "p50_input": sizes[math.ceil(len(rows) * 0.50) - 1],
            "p95_input": sizes[math.ceil(len(rows) * 0.95) - 1],
            "max_input": max(sizes),
            "total_ms": round(sum(times), 2),
            "p50_ms": times[math.ceil(len(rows) * 0.50) - 1],
            "p95_ms": times[math.ceil(len(rows) * 0.95) - 1],
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = args.trials.read_bytes()
    cases = calibration.bank()
    archive = pack(json.loads(data), cases)
    raw = restore(archive, cases)
    if hashlib.sha256(data).hexdigest() != archive["trials_sha256"]:
        raise ValueError("Expected the unmodified trials.json next to model.log.")
    log = args.trials.with_name("model.log").read_bytes()
    calls = parse_log(log.decode(encoding="utf-8", errors="replace"))
    report = {
        "trials_sha256": archive["trials_sha256"],
        "log_sha256": hashlib.sha256(log).hexdigest(),
        "columns": ["task", "input_tokens", "total_ms"],
        "calls": calls,
        "summary": summarize_cost(order(raw["trials"]), calls),
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, separators=(",", ":"))
        stream.write("\n")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
