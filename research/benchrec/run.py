"""Run from the repository root with python -B -m research.benchrec.run."""

import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from io import TextIOWrapper
from pathlib import Path
from typing import BinaryIO

from .bounds import evaluate
from .replay import Batch, read, replay

TRAIN = Path(__file__).resolve().parents[2] / "data/benchrec-v3/BenchRec_cash_v1.0_train.csv"
SHA256 = "a7d66dc4a2fcf65abc1047d9f60905dfd248bad9db4c34920c3a9c86e6fadefb"


def check_file(stream: BinaryIO) -> None:
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    if digest.hexdigest() != SHA256:
        raise ValueError("Training CSV SHA-256 mismatch")
    _ = stream.seek(0)


def _number(value: object) -> int | float:
    if not isinstance(value, Fraction):
        raise TypeError("Unexpected data in aggregate output")
    return value.numerator if value.denominator == 1 else round(float(value), 8)


def report(batch: Batch) -> str:
    cases, audit = replay(batch)
    if audit["group_conflicts"] or audit["import_after_match"]:
        raise ValueError("Unresolved label consistency or chronology")
    cells: dict[str, Counter[str]] = defaultdict(Counter)
    for c in cases:
        if c.cell is not None:
            keys, same, gap = c.cell
            cells[f"keys{keys}_today{int(same)}_gap{gap}"].update(
                {
                    "n": 1,
                    "rescued": int(c.gain > 0),
                    "regressed": int(c.gain < 0),
                    "changed": int(c.changed),
                    "unknown": int(not c.labels),
                    "extra_wrong": int(c.after == "wrong") - int(c.before == "wrong"),
                }
            )
    result = {
        **evaluate(cases),
        "input_sha256": SHA256,
        "audit": audit,
        "cells": cells,
        "days": len({c.day for c in cases}),
        "first": str(min(c.day for c in cases)),
        "last": str(max(c.day for c in cases)),
    }
    return json.dumps(result, sort_keys=True, indent=2, default=_number, allow_nan=False)


def main() -> None:
    with TRAIN.open("rb") as raw:
        check_file(raw)
        with TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
            batch = read(stream)
    print(report(batch))


if __name__ == "__main__":
    main()
