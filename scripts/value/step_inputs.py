"""Freeze read-only tool options for each sample before opening that sample's answers."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, verify
from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, answers, step_policy, step_reader, step_teacher
from scripts.value.answer_scoring import tokenize
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import SOURCES, TRIALS, WIKI, controls
from scripts.value.procedures import ROLES, WORKERS
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE

SPLITS = {"first": ("main", "main_m"), "check": ("next", "next_m"), "other": ("hot", "hot_b")}
SIZES = (100, 200, 400)
PROTOCOL = "verified-steps-1"


def features(q: step_reader.Query) -> Row:
    return {"n": len(q.options), "role": q.role, "nav": hash_value(q.nav),
            "goal": [hash_value(k) for k in q.goal]}


def observation(row: Row, worker: str) -> Row:
    record: Row = {"worker": worker, "id": answer_sources.identity(WIKI, row["_id"])}
    docs = [name + "\n" + " ".join(parts) for name, parts in row["context"]]
    q = step_reader.anchor(row["question"], docs)
    if q:
        label = step_teacher.teach(q, row["evidences"], row["answer"])
        record.update(features(q), teaching=label, read="unknown")
        if label:
            text = step_reader.outcomes(q, docs).get(label)
            record["read"] = ("missing" if text is None else "correct" if
                              tokenize(text) == tokenize(row["answer"]) else "incorrect")
    return record


def history_records(root: Path) -> list[Row]:
    original = json.loads(BASELINE.read_bytes())["datasets"][WIKI]
    check(verify(root, WIKI) == original["sha256"], "Public source changed")
    raw = json.loads((root / FILES[WIKI][0]).read_bytes())
    keys = answer_sources.select(WIKI, [r["_id"] for r in raw], count=1000)
    chosen = keys[:200] + keys[800:]
    wanted = set(chosen)
    index = {row["_id"]: row for row in raw if row["_id"] in wanted}
    return [index[k] for k in chosen]


def history(root: Path) -> list[Row]:
    return [observation(row, WORKERS[i // 100]) for i, row in enumerate(history_records(root))]


def prepare(item: Row, arm: str) -> tuple[Row, Row]:
    record: Row = {"id": item["id"], "prompt": hash_value(answers.render(item, arm))}
    docs = item["passages"][arm]
    check(0 < len(docs) <= 5, "Invalid input size")
    q = step_reader.anchor(item["question"], docs)
    if not q:
        return record, {}
    outputs = step_reader.outcomes(q, docs)
    record.update(features(q), expert=step_reader.expert(q),
                  options={k: hash_value(tokenize(v)) for k, v in outputs.items()})
    return record, outputs


def validate(row: Row, *, training: bool) -> None:
    def digest(s: str) -> bool:
        return isinstance(s, str) and bool(re.fullmatch("[a-f0-9]{64}", s))

    def path(s: str) -> bool:
        return isinstance(s, str) and bool(re.fullmatch("[a-z_]+[.][a-z_]+", s))

    fields = {"id", "worker" if training else "prompt"}
    if "nav" in row:
        fields.update(("role", "nav", "goal", "n"))
        fields.update(("teaching", "read") if training else ("expert", "options"))
    check(fields == row.keys(), "Missing or unexpected fields")
    check(digest(row["id"]), "Invalid identifier")
    if training:
        check(row["worker"] in WORKERS, "Different worker")
    else:
        check(digest(row["prompt"]), "Different prompt")
    if "nav" in row:
        check(row["role"] in ROLES and type(row["n"]) is int and row["n"] in (1, 2)
              and digest(row["nav"]) and isinstance(row["goal"], list) and bool(row["goal"])
              and all(map(digest, row["goal"])),
              "Invalid input")
        if training:
            check((row["teaching"] is None and row["read"] == "unknown")
                  or (bool(row["teaching"]) and path(row["teaching"])
                      and row["read"] in ("correct", "incorrect", "missing")),
                  "Invalid demonstration")
        else:
            check(isinstance(row["options"], dict)
                  and (row["expert"] is None or path(row["expert"]))
                  and all(path(k) and digest(v) for k, v in row["options"].items()),
                  "Invalid terminal options")


def predictions(lessons: list[Row], tasks: Row) -> Row:
    return {name: {str(n): step_policy.propose(lessons[:n], rows) for n in SIZES}
            for name, rows in tasks.items()}


def replay(bundle: Row, prior: Row, split: str) -> Row:
    check(bundle["protocol"] == PROTOCOL and bundle["split"] == split
          and set(bundle["trials"]) == set(SPLITS[split]), "Wrong input study")
    lessons = bundle["history"]
    for row, previous in zip(lessons, prior["history"], strict=True):
        validate(row, training=True)
        check((row["id"], row["worker"]) == (previous["id"], previous["worker"]),
              "Teaching history changed")
    for name, rows in bundle["trials"].items():
        for row, old in zip(rows, prior["trials"][name], strict=True):
            validate(row, training=False)
            check(row["id"] == old["id"] and row["prompt"] == old["prompt"],
                  "Recipient or evidence changed")
    plans = predictions(lessons, bundle["trials"])
    check(hash_value(plans) == bundle["plans"], "Predicted steps changed")
    check(all(type(v) is int and v > 0 for v in bundle["time_us"].values())
          and set(bundle["time_us"]) == {"history", "policies", *SPLITS[split]},
          "Missing timing")
    return plans


def capture(split: str, root: Path, sources: dict[str, Path], folder: Path) -> Row:
    prior = json.loads((RESULTS / "procedures.json").read_bytes())
    start = perf_counter_ns()
    lessons = history(root)
    timings = {"history": elapsed(start)}
    locks = controls()
    tasks, vault = {}, {}
    for name in SPLITS[split]:
        source, stage, arm, _ = TRIALS[name]
        entries = answers.verified(sources[stage] / f"{source}-inputs.json",
                                   locks[stage][source]["inputs"])
        start = perf_counter_ns()
        records = [prepare(row, "S" if arm == "B" else arm) for row in entries]
        timings[name] = elapsed(start)
        tasks[name] = [r for r, _ in records]
        vault[name] = {r["id"]: v for r, v in records}
    start = perf_counter_ns()
    plans = predictions(lessons, tasks)
    timings["policies"] = elapsed(start)
    public = {"protocol": PROTOCOL, "split": split, "history": lessons, "trials": tasks,
              "time_us": timings, "plans": hash_value(plans)}
    check(replay(public, prior, split) == plans, "Unstable prediction")
    save(folder / "local-values.json", vault)
    save(folder / f"steps-{split}.json", public)
    return public


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--split", choices=SPLITS, required=True)
    for stage in SOURCES:
        cli.add_argument("--" + stage, type=Path)
    args = cli.parse_args()
    sources = {s: getattr(args, s) for s in SOURCES}
    if any(sources[TRIALS[k][1]] is None for k in SPLITS[args.split]):
        cli.error("Supply each input directory needed for this split")
    folder = fresh(args.out)
    print("Preparing", folder.name, flush=True)
    sample = capture(args.split, args.root, sources, folder)
    print("History", Counter(r.get("read", "unparsed") for r in sample["history"]))
    print("Choices", sample["plans"])


if __name__ == "__main__":
    main()
