"""Reproduce original fits, run predeclared controls and seal paired answer inputs."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from benchmark.datasets import FILES, SAG
from benchmark.protocol import canonical, check, hash_value
from scripts.value.answer_sources import SAMPLE_SIZE, prepare
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry
from scripts.value.robustness import BUDGETS, diagnostics, reproduce, rescore, title_folds
from scripts.value.transfer_evidence import BASELINE, load_inputs
from scripts.value.transfer_evidence import replay as audit_original

RESULTS = BASELINE.parent.parent / "v0.5.1"
PROTOCOL = "public-controls-1"


def _outside_sources(name: str) -> list[str]:
    check(name in FILES, "Unknown source")
    return [k for k in FILES if k != name and (k in SAG) == (name in SAG)]


def outside_entries(sources: dict[str, list[Entry]], name: str) -> list[Entry]:
    entries = []
    for other in _outside_sources(name):
        items = sources[other]
        indices = sorted(range(len(items)), key=lambda i: hash_value(["cross", other, i]))
        entries.extend(items[i] for i in indices[:600])
    return entries


def verify_sizes(rows: list[Row], sizes: Row, outside: int, titles: Row | None) -> None:
    counts = Counter(r["fold"] for r in rows)
    expected: dict[str, list[int]] = {"cross": [outside]}
    for index in range(FOLDS):
        _, train, _, _ = crossfit(index)
        total = sum(counts[i] for i in train)
        for arm, count in (("permuted", total), ("worker_b", counts[train[1]]),
                           ("worker_c", counts[train[2]])):
            expected.setdefault(arm, []).append(count)
        for n in BUDGETS:
            expected.setdefault(f"n{n}", []).append(min(n, total))
        if titles is not None:
            expected.setdefault("disjoint", []).append(sum(titles["counts"][i] for i in train))
    check(expected == sizes, "Wrong history size")


def baseline() -> Row:
    original = json.loads((RESULTS / "ranking.json").read_bytes())
    check(original["summary"] == audit_original(original), "Different ranking baseline")
    return original


def replay(payload: Row, original: Row) -> Row:
    check(payload["protocol"] == PROTOCOL and payload["ranking"] == hash_value(original)
          and payload["count"] == SAMPLE_SIZE and payload["studies"].keys() == FILES.keys(),
          "Invalid controls")
    summary = {}
    for name, data in payload["studies"].items():
        source = original["studies"][name]
        total = sum(min(600, len(original["studies"][k]["rows"])) for k in _outside_sources(name))
        check((data["titles"] is not None) == (name in SAG), "Wrong title control")
        verify_sizes(source["rows"], data["sizes"], total, data["titles"])
        check(all(re.fullmatch("[a-f0-9]{64}", data[k]) for k in
                  ("inputs", "references", "selected")), "Missing digest")
        summary[name] = rescore(source, data)
    return summary


def save(file: Path, value: object) -> None:
    with file.open("x", encoding="utf8", newline="\n") as f:
        f.write(canonical(value) + "\n")


def capture(root: Path, folder: Path, original: Row) -> Row:
    print("Capture", folder.name, flush=True)
    sources = {}
    references = json.loads(BASELINE.read_bytes())["datasets"]
    studies = {}
    for name in FILES:
        items = load_inputs(root, name, references[name])
        sources[name] = items
        ranks = reproduce(items, original["studies"][name])
        selected = original["summary"][name]["selection"]
        inputs, refs, titles = prepare(root, name, items, ranks, selected)
        save(folder / f"{name}-inputs.json", inputs)
        save(folder / f"{name}-references.json", refs)
        strict, groups = title_folds(titles) if titles else (None, None)
        # Keep fold membership for the second pass, never the title or question.
        studies[name] = {
            "titles": groups, "strict": strict, "inputs": hash_value(inputs),
            "references": hash_value(refs), "selected": hash_value([x["id"] for x in inputs]),
        }
        print(name, "all original models and ranks confirmed", flush=True)
    for name, sample in studies.items():
        history = outside_entries(sources, name)
        positions, sizes = diagnostics(sources[name], history, sample.pop("strict"))
        sample.update(positions=positions, sizes=sizes)
        print(name, "controls complete", flush=True)
    payload = {"protocol": PROTOCOL, "ranking": hash_value(original),
               "count": SAMPLE_SIZE, "studies": studies}
    payload["summary"] = replay(payload, original)
    save(folder / "robustness.json", payload)
    return payload


def main() -> None:
    from scripts.value.team import fresh

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original = baseline()
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
    else:
        payload = capture(args.root, fresh(args.out), original)
    summary = replay(payload, original)
    check(summary == payload["summary"], "Changed controls")
    for name, scores in summary.items():
        print(name, {k: round(v["all5"], 4) for k, v in scores.items()})


if __name__ == "__main__":
    main()
