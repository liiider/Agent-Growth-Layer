"""Rebuild every packet, execute the proposals, and check outcomes without a model."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from . import blind, desk, packets, shop
from .kernel import Row


def check(index: Row, rows: list[Row]) -> dict[str, Row]:
    calls: dict[str, Row] = {}
    threads = set()
    for (key, prompt), row in zip(blind.schedule(index), rows, strict=True):
        usage = row["usage"]
        if (not blind.describe(key, prompt).items() <= row.items()
                or not re.fullmatch("[0-9a-f]{64}", row["thread"]) or row["thread"] in threads
                or not isinstance(row["answer"], str) or row["ns"] <= 0
                or not 0 <= usage["cached_input_tokens"] <= usage["input_tokens"]
                or usage["output_tokens"] <= 0 or key in calls):
            raise ValueError("Unverified session or changed request.")
        calls[key] = row
        threads.add(row["thread"])
    if len(calls) != 177 or len(index["hits"]) != 50:
        raise ValueError("Incomplete schedule.")
    return calls


def charge(record: Row, totals: Counter[str]) -> Row:
    usage = record["usage"]
    totals.update(calls=1, input=usage["input_tokens"], output=usage["output_tokens"],
                  cached=usage["cached_input_tokens"], model_ns=record["ns"], size=record["size"])
    return desk.decode(record["answer"])


def initialize(calls: dict[str, Row], arm: str, total: Counter[str]) -> dict[int, desk.Snapshot]:
    draft: Row = {}
    snapshots = {}
    for epoch in (1, 2):
        if arm == "T":
            draft = shop.read("table")
        else:
            update = charge(calls[f"writer-{epoch}"], total)
            allowed = {r["source"] for t in shop.topics() for r in shop.current(t, epoch)
                       if r["source"].endswith("@" + str(epoch))}
            draft.update({k: v for k, v in update.items() if k in allowed})
        snapshots[epoch] = desk.prepare(epoch, arm, draft)
    return snapshots


def execute(calls: dict[str, Row], arm: str, total: Counter[str]) -> dict[str, Row]:
    plans = initialize(calls, arm, total) if arm in ("T", "W", "D") else {}
    answers = {}
    for q in shop.orders():
        for epoch in (1, 2):
            key = packets.key(q, epoch)
            with desk.Case(q) as case:
                if plans and q["topic"] in plans[epoch]:
                    proposal = case.suggest(plans[epoch])
                else:
                    actual = "I" if plans else arm
                    total["fallback"] += bool(plans)
                    call = calls[actual + "-" + packets.key(q, 1 if arm == "N" else epoch)]
                    values = "".join(case.read(i) for i in range(len(q["bits"])))
                    if values != q["bits"]:
                        raise ValueError("Prompt did not match the current case.")
                    proposal = (desk.decode(call["answer"]) if arm == "N" and epoch == 2
                                else charge(call, total))
                state = case.submit(epoch, proposal)
                total["reads"] += case.lookups
                answers[key] = dict(proposal=proposal, state=state, fields=list(case.reads))
    return answers


def old_receipts(out: Row, arm: str, snapshot: dict[int, desk.Snapshot]) -> Row:
    """Try the same 25 formerly valid offers under the replacement policy."""
    accepted = []
    for q in shop.orders():
        old = out["T"][packets.key(q, 1)]["state"]
        with desk.Case(q) as case:
            if arm == "binding":
                allow = case.submit(2, old) == old
            elif snapshot and q["topic"] in snapshot[2]:
                if q["topic"] in snapshot[1]:
                    case.suggest(snapshot[1])
                allow = case.resume(old, snapshot[2]) == old
            else:
                allow = (out[arm][packets.key(q, 2)]["state"] == old and desk.binding(q, 2, old))
            if allow:
                accepted.append(q["id"])
    unchanged = {q["id"] for q in shop.orders() if shop.expected(q, 1) == shop.expected(q, 2)}
    return {"old_pass": len(unchanged.intersection(accepted)),
            "old_misuse": len(set(accepted) - unchanged),
            "old_blocked": sorted(unchanged - set(accepted)),
            "old_leaked": sorted(set(accepted) - unchanged)}


def grade(answers: Row) -> Row:
    total: Counter[str] = Counter()
    errors = []
    for q in shop.orders():
        before = shop.expected(q, 1)
        for epoch in (1, 2):
            key = packets.key(q, epoch)
            row, wanted = answers[key], shop.expected(q, epoch)
            proposed, saved = row["proposal"], row["state"]
            ok = proposed == saved == wanted
            total["correct"] += ok
            total["exceptions"] += ok and shop.exception(q, epoch)
            total["refused"] += saved is None
            total["held"] += proposed.get("tool") == "hold"
            total["wrong_dispatch"] += bool(saved and not ok and saved["tool"] != "hold")
            if epoch == 2 and before != wanted:
                total["revised_ok"] += ok
                stale = proposed.get("tool") != "hold" and any(
                    proposed.get(k) == before[k] for k in ("source", "desk")
                )
                total["stale_attempt"] += stale
                total["stale_commit"] += stale and saved is not None
            if not ok:
                errors.append(key)
    return {**total, "errors": errors, "trace": packets.digest(packets.compact(answers))}


def assess(index: Row, rows: list[Row], timings: Row | None = None) -> Row:
    calls = check(index, rows)
    report, out = {}, {}
    arms = "NMFITWD"
    for arm in arms:
        total: Counter[str] = Counter()
        start = perf_counter_ns()
        out[arm] = execute(calls, arm, total)
        if timings is not None:
            timings[arm] = perf_counter_ns() - start
        report[arm] = {**total, **grade(out[arm])}
    for arm in (*arms, "binding"):
        snapshot = initialize(calls, arm, Counter()) if arm in "TWD" else {}
        report.setdefault(arm, {}).update(old_receipts(out, arm, snapshot))
    return report


def freeze(index: Row, folder: Path) -> Row:
    rows = [json.loads((folder / (key + ".json")).read_bytes()) for key, _ in blind.schedule(index)]
    times = {}
    result = assess(index, rows, times)
    return {"rows": rows, "summary": result, "local_ns": times}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect", type=Path)
    args = cli.parse_args()
    index = json.loads((shop.ROOT / "index.json").read_bytes())
    if args.collect:
        archive = freeze(index, args.collect)
        with (args.collect / "trial.json").open("x", encoding="utf8") as f:
            f.write(packets.compact(archive) + "\n")
    else:
        archive = json.loads((shop.ROOT / "trial.json").read_bytes())
        if assess(index, archive["rows"]) != archive["summary"]:
            raise ValueError("Different results.")
    print(packets.compact(archive["summary"]))


if __name__ == "__main__":
    main()
