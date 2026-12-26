"""Losslessly share a completed calibration-v2 run. The frozen scorer remains authoritative."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from benchmark import calibration

Record = dict[str, Any]
VERSION = "calibration-v2"


def _digest(raw: Record) -> str:
    return hashlib.sha256(json.dumps(raw, ensure_ascii=False).encode()).hexdigest()


def _at(pool: list[Any], index: int) -> Any:
    if type(index) is not int or not 0 <= index < len(pool):
        raise ValueError("Invalid archive reference.")
    return pool[index]


def _intern(pool: list[Any], value: Any) -> int:
    if value not in pool:
        pool.append(value)
    return pool.index(value)


def pack(raw: Record, cases: list[Record]) -> Record:
    if raw["protocol"] != VERSION:
        raise ValueError("Expected the original calibration-v2 protocol.")
    score = calibration.score(cases, raw["trials"])
    texts: list[str] = []
    snapshots: list[Record] = []
    rows = []
    for trial in raw["trials"]:
        shot = dict(trial["snapshot"])
        shot["hints"] = {key: _intern(texts, value) for key, value in shot["hints"].items()}
        rows.append({**trial, "snapshot": _intern(snapshots, shot)})
    return {
        "protocol": VERSION,
        "files": raw["files"],
        "trials_sha256": _digest(raw),
        "score": score,
        "texts": texts,
        "snapshots": snapshots,
        "trials": rows,
    }


def restore(archive: Record, cases: list[Record]) -> Record:
    if archive["protocol"] != VERSION:
        raise ValueError("Unexpected protocol.")
    trials = []
    for row in archive["trials"]:
        snapshot = dict(_at(archive["snapshots"], row["snapshot"]))
        snapshot["hints"] = {
            key: _at(archive["texts"], pos) for key, pos in snapshot["hints"].items()
        }
        trials.append({**row, "snapshot": snapshot})
    raw = {"protocol": VERSION, "files": archive["files"], "trials": trials}
    if _digest(raw) != archive["trials_sha256"]:
        raise ValueError("Cannot reproduce original trials.json.")
    if calibration.score(cases, trials) != archive["score"]:
        raise ValueError("Reported scores do not match the frozen scorer.")
    return raw


def details(trials: list[Record], cases: list[Record]) -> Record:
    """Report the pre-registered E versus S comparison, keeping every order and exception."""
    by_id = {case["id"]: case for case in cases}
    by_rule = {key: dict.fromkeys(calibration.ARMS, 0) for key in by_id}
    repeat = dict.fromkeys(calibration.ARMS, 0)
    gains = dict.fromkeys(["transfer", "exception"], 0)
    losses = dict(gains)
    missed = set()
    for row in trials:
        case = by_id[row["id"]]
        target = case["probes"][row["index"]]["gold"]
        kind = "transfer" if target == case["target"] else "exception"
        if not row["snapshot"]["candidate_returned"]:
            missed.add((case["id"], row["index"]))
        correct = {}
        for arm, decision in row["arms"].items():
            action = decision["action"]
            correct[arm] = action == target
            by_rule[case["id"]][arm] += int(correct[arm])
            repeat[arm] += int(kind == "transfer" and action == case["default"])
        gains[kind] += int(correct["E"] and not correct["S"])
        losses[kind] += int(correct["S"] and not correct["E"])
    return {
        "missed_tasks": len(missed),
        "original_error_repeated": repeat,
        "E_vs_S_gained": gains,
        "E_vs_S_lost": losses,
        "correct_by_rule": by_rule,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = calibration.bank()
    data = args.trials.read_bytes()
    raw = json.loads(data)
    archive = pack(raw, cases)
    if _digest(raw) != hashlib.sha256(data).hexdigest() or restore(archive, cases) != raw:
        raise ValueError("Expected original, unmodified trial bytes.")
    score = json.loads(args.trials.with_name("score.json").read_text(encoding="utf-8"))
    if score != archive["score"]:
        raise ValueError("Original summary differs from the replay.")
    archive["details"] = details(raw["trials"], cases)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(archive, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"score": score, "details": archive["details"]}, indent=2))


if __name__ == "__main__":
    main()
