"""Reconstruct equal-size feedback arms before scoring unseen short answers."""

import argparse
import json
import re
from dataclasses import replace
from pathlib import Path

from agent_growth import GrowthEngine

from benchmark.protocol import check, hash_value
from scripts.value import amend, amend_study
from scripts.value.answer_sources import SAMPLE_SIZE, prepare
from scripts.value.budgets import link
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry, learn
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

SIZES = {"2wikimultihopqa": 400, "musique": 100}
OFFSET = 2 * SAMPLE_SIZE
PROTOCOL = "matched-answer-inputs-1"


def _restore(
    name: str, entries: list[Entry], plans: list[Row], prior: Row, engine: GrowthEngine,
) -> tuple[list[dict[str, list[int]]], list[Row]]:
    ranks = [{"R": item.pool.order["raw"]} for item in entries]
    audits = []
    for held in range(FOLDS):
        _, other, _, _ = crossfit(held)
        history = [v for v in entries if v.fold in other]
        indices = [i for i, v in enumerate(entries) if v.fold == held]
        field = plans[held]["fixed"]
        known = amend.supports(history, field)
        groups, _ = amend.assignments(known)
        edits = {i: k for i, k in groups["n20"].items() if k != known[i].visible}
        verified, proofs, retire = amend.reviewed(
            engine, name, held, "fixed", field, history, edits,
        )
        check(verified == edits and len(verified) == 20, "Different approved omissions")
        groups["n20"] = {**groups["visible"], **verified}
        models = {}
        for arm, label in (("visible", "P"), ("n20", "T")):
            train = [replace(history[i], gold=frozenset((key,)))
                     for i, key in groups[arm].items()]
            output, log = learn(train, [entries[i].pool for i in indices])
            models[arm] = log["artifact"]
            for idx, order in zip(indices, output, strict=True):
                locations = [j for j, d in enumerate(order, 1) if d in entries[idx].gold]
                check(locations == prior["positions"][idx][arm]
                      and set(order) <= set(entries[idx].pool.ids), "Ranks did not reproduce")
                ranks[idx][label] = order
        audits.append({"count": len(known), "proofs": proofs, "models": models,
                       "retired": retire()})
        print(name, held, "ranks confirmed, evidence quarantined", flush=True)
    return ranks, audits


def capture(root: Path, folder: Path, name: str, original: Row, prior: Row) -> Row:
    plans = original["summary"][name]["selection"]
    entries = load_inputs(root, name, json.loads(BASELINE.read_bytes())["datasets"][name])
    old = prior["studies"][name]["fixed"]
    ranks, audits = _restore(name, entries, plans, old, GrowthEngine(folder / f"{name}.db"))
    full, refs, _ = prepare(
        root, name, entries, ranks, plans, offset=OFFSET, count=SIZES[name],
    )
    subset = []
    for item in full:
        record = {"id": item["id"], "question": item["question"]}
        for field in ("passages", "clipped"):
            record[field] = {"S": item[field]["S"], "V": item[field]["P"], "M": item[field]["T"]}
        subset.append(record)
    links = link(root, name, original, offset=OFFSET, count=SIZES[name])
    check([r["id"] for r in links] == [r["id"] for r in subset], "Unpaired sample")
    save(folder / f"{name}-inputs.json", subset)
    save(folder / f"{name}-references.json", refs)
    return {"links": links, "audits": audits, "inputs": hash_value(subset),
            "references": hash_value(refs)}


def _audit(study: Row, prior: Row) -> None:
    check(all(re.fullmatch("[a-f0-9]{64}", study[k]) for k in ("inputs", "references")),
          "Missing input digest")
    check(len(study["audits"]) == FOLDS, "Incomplete fold evidence")
    events = set()
    for audit, old in zip(study["audits"], prior["log"], strict=True):
        check(audit["count"] == old["count"] and audit["retired"] == len(audit["proofs"]) == 20
              and all(re.fullmatch("[a-f0-9]{64}", audit["models"][k]) for k in ("visible", "n20")),
              "Missing paired model or approval")
        for proof, expected in zip(audit["proofs"], old["proofs"], strict=True):
            check(proof["fingerprint"] == expected["fingerprint"] and proof["missed"] is True
                  and proof["blocked"] is True and proof["review"] and proof["event"]
                  and proof["event"] not in events, "Different or missing reviewed source")
            events.add(proof["event"])


def cases(
    links: list[Row], count: int, earlier: list[Row], rows: list[Row], plans: list[Row],
    matched: list[Row], *, offset: int = OFFSET, review: bool = False,
) -> list[Row]:
    ids = [v["id"] for v in earlier + links]
    indices = [v["index"] for v in earlier + links]
    check(ids == sorted(set(ids)) and len(earlier) == offset
          and len(set(indices)) == len(ids) == count + offset
          and all(type(i) is int and 0 <= i < len(rows) for i in indices), "Bad question sample")
    result = []
    for record in links:
        idx = record["index"]
        row = rows[idx]
        fixed = plans[row["fold"]]["fixed"]
        arms = {"S": matched[idx]["gap"] if review else row["positions"][fixed],
                "V": matched[idx]["visible"], "M": matched[idx]["shown" if review else "n20"]}
        hits = {arm: sum(p <= 5 for p in pos) == row["needed"] for arm, pos in arms.items()}
        result.append({"id": record["id"], **hits})
    return result


def replay(bundle: Row, original: Row, prior: Row) -> Row:
    first = json.loads((RESULTS / "budgets.json").read_bytes())
    other = json.loads((RESULTS / "adaptive.json").read_bytes())
    check(bundle["protocol"] == PROTOCOL and bundle["matched"] == hash_value(prior)
          and first["ranking"] == other["ranking"] == prior["ranking"] == hash_value(original)
          and set(bundle["studies"]) == set(SIZES), "Different matched trial")
    result = {}
    for name, count in SIZES.items():
        study = bundle["studies"][name]
        matched = prior["studies"][name]["fixed"]
        _audit(study, matched)
        result[name] = cases(
            study["links"], count, first["link"][name] + other["studies"][name]["links"],
            original["studies"][name]["rows"], original["summary"][name]["selection"],
            matched["positions"],
        )
    return result


def inputs() -> tuple[Row, Row]:
    original = baseline()
    prior = json.loads((RESULTS / "amend.json").read_bytes())
    check(prior["summary"] == amend_study.replay(prior, original), "Different feedback results")
    return original, prior


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original, prior = inputs()
    if args.replay:
        bundle = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        studies = {n: capture(args.root, folder, n, original, prior) for n in SIZES}
        bundle = {"protocol": PROTOCOL, "matched": hash_value(prior), "studies": studies}
        bundle["summary"] = replay(bundle, original, prior)
        save(folder / "effect.json", bundle)
    result = replay(bundle, original, prior)
    check(result == bundle["summary"], "Changed matched cases")
    for name, sample in result.items():
        print(name, len(sample), {k: sum(r[k] for r in sample) for k in "SVM"})


if __name__ == "__main__":
    main()
