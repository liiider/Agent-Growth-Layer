"""Describe response changes between the original V2 and the reviewed development bank.

This secondary analysis has no influence on selection, scores or approval thresholds.
"""

import argparse
import json
from pathlib import Path

from benchmark.blind import reviewed_cases
from benchmark.protocol import HERE, Record, check
from benchmark.recount import read_document, verify_public
from benchmark.registry import locked


def separate(old: list[Record], new: list[Record], key: dict[tuple[str, int], str]) -> Record:
    """Join on rule, item, permutation and arm. Compare operations, never bare letters."""
    pairs = {}
    for item in old:
        slot = (item["id"], item["index"], item["order"])
        check(slot not in pairs, "Repeated original trial")
        pairs[slot] = item["arms"]
    counts: Record = {"identical": {}, "edited": {}}
    for row in new:
        pos = (row["id"], row["index"])
        check(pos in key, "No shared answer")
        gold = key[pos]
        for order, answers in row["answers"].items():
            prior = pairs.pop((*pos, order), None)
            check(prior is not None and set(prior) == set(answers), "Mismatched trial")
            for arm, now in answers.items():
                then = prior[arm]
                same = then["prompt_sha256"] == now["prompt_sha256"]
                group = counts["identical" if same else "edited"]
                tally = group.setdefault(arm, {"calls": 0, "changed": 0, "gained": 0, "lost": 0})
                first, last = then["action"], now["action"]
                tally["calls"] += 1
                tally["changed"] += int(first != last)
                tally["gained"] += int(first != gold and last == gold)
                tally["lost"] += int(first == gold and last != gold)
    check(not pairs and bool(new), "Incomplete comparison")
    return counts


def compare(docs: list[Record]) -> Record:
    from benchmark.calibration import bank
    from scripts.calibration_archive import restore

    def answers(cases: list[Record]) -> dict[tuple[str, int], str]:
        return {(c["id"], i): p["gold"] for c in cases for i, p in enumerate(c["probes"])}

    verify_public(docs, locked())
    original = bank()
    key = answers(original)
    check(key == answers(reviewed_cases()), "Different answer keys")
    result = {}
    for doc in docs:
        meta = doc["meta"]
        model = meta["target"]
        name = HERE.parent / "docs/testing/v0.5" / f"calibration-{model}.json"
        raw = restore(read_document(name), original)
        check(raw["files"]["llama-server.exe"] == meta["runtime_sha256"]
              and raw["files"][model + ".gguf"] == meta["model_sha256"], "Changed model")
        result[model] = separate(raw["trials"], doc["trace"], key)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare([read_document(p) for p in args.reports]), indent=2))
