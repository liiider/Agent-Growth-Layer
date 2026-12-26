"""Compare the two human-defined state descriptions with a cheap, order-free encoder."""

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import Row, public
from scripts.value.encoder import encoder, features
from scripts.value.routing import Vector, cosine
from scripts.value.semantic import BGE, decode_features, summarize, vectors_from
from scripts.value.strong import evidence, fields


def descriptions(spec: Row) -> list[str]:
    return [v["description"] for rule in spec.values() for v in rule["values"].values()]


def decisions(cases: list[Row], spec: Row, vectors: Mapping[str, Vector]) -> list[Row]:
    rows = []
    for case in cases:
        name = case["id"]
        states = spec[name]["values"]
        check(len(states) == 2 and "defer" not in states, "Expected two fact states")
        for i, task in enumerate(case["probes"]):
            question = vectors[task["task"]]
            scores = {k: cosine(question, vectors[v["description"]]) for k, v in states.items()}
            winner, runner = sorted(scores, key=lambda k: (-scores[k], k))
            rows.append({
                "id": name, "i": i, "value": winner, "margin": scores[winner] - scores[runner],
                "facts": {"cosine": states[winner]["action"]},
            })
    return rows


def threshold(observed: list[tuple[str, float, bool]], held: str) -> float | None:
    for step in range(21):
        cutoff = step / 100
        passed = [ok for name, gap, ok in observed if name != held and gap >= cutoff]
        if len(passed) >= 4 and all(passed):
            return cutoff
    return None


def replay(sample: Row, data: Row, spec: Row) -> Row:
    check(sample["semantic"] == hash_value(data) and sample["spec"] == hash_value(spec),
          "Changed inputs")
    cases = public()
    vectors = vectors_from(cases, data)
    extra = decode_features(set(descriptions(spec)), sample["features"])
    rows = decisions(cases, spec, {**vectors, **extra})
    truth = {(c["id"], i): p["gold"] for c in cases for i, p in enumerate(c["probes"])}
    marked = [(r["id"], r["margin"], r["facts"]["cosine"] == truth[r["id"], r["i"]])
              for r in rows]
    thresholds = {name: threshold(marked, name) for name in spec}
    for row in rows:
        cutoff = thresholds[row["id"]]
        row["direct"] = cutoff is not None and row["margin"] >= cutoff
    used = [r for r in rows if r["direct"]]
    return {
        "totals": summarize(cases, rows, "facts", "cosine"), "rows": rows,
        "thresholds": thresholds, "direct": len(used),
        "direct_errors": sum(r["facts"]["cosine"] != truth[r["id"], r["i"]] for r in used),
        "precompute": {k: sum(r[k] for r in sample["features"].values())
                       for k in ("us", "tokens")},
        "questions": data["score"]["costs"]["question"],
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--out", type=Path, default=Path("data/value-facts"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--bge", type=Path)
    args = cli.parse_args()
    spec, data = fields(), evidence()
    if args.replay:
        sample = json.loads(args.replay.read_bytes())
        result = replay(sample, data, spec)
        check(result == sample["score"], "Fact replay failed")
    else:
        folder = args.out / uuid4().hex
        folder.mkdir(parents=True, exist_ok=False)
        with encoder(args.runtime, args.bge, folder, BGE) as client:
            vectors = features(client, descriptions(spec))
        sample = {"semantic": hash_value(data), "spec": hash_value(spec), "features": vectors}
        result = replay(sample, data, spec)
        with (folder / "facts.json").open("x", encoding="utf8", newline="\n") as out:
            out.write(canonical({**sample, "score": result}) + "\n")
        print("Capture", folder.name)
    print(canonical({k: v for k, v in result.items() if k != "rows"}))


if __name__ == "__main__":
    main()
