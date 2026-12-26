"""Export past relationships, run a writer without targets, then stage current cases."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

from benchmark.protocol import check, hash_value
from scripts.value import answers, compare_passages, windows
from scripts.value.decisions import Row, prompt_hash
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import MODEL
from scripts.value.team import elapsed, fresh

PROCESS = uuid4().hex
WIRE = {"model": "local", "temperature": 0, "seed": 42, "max_tokens": 1,
        "cache_prompt": False, "grammar": "root ::= [ABC]"}


def load(path: Path):
    return json.loads(path.read_bytes())


def history(held: int, tasks: list[Row], grades: Row) -> list[Row]:
    _, old, _, _ = crossfit(held)
    return [{"id": r["id"], "fold": r["fold"], "workflow": r["workflow"],
             "signs": r["signs"], "winner": grades[r["id"]]["winner"]}
            for r in tasks if r["fold"] in old]


def current(key: str, item: Row) -> Row:
    pair = compare_passages.extract(item["question"], item["passages"]["B"])
    if pair is None:
        raise ValueError("Cannot extract requested current task")
    return {"id": key, "question": item["question"], "options": list(pair.options),
            "workflow": pair.workflow, "signs": pair.signs}


def write(folder: Path) -> None:
    start = perf_counter_ns()
    source = load(folder / "source.json")
    ledger, guides = windows.teach(source["fold"], source["prior"])
    destination = folder / "recipient"
    destination.mkdir()
    save(destination / "methods.json", guides)
    save(destination / "counts.json", ledger)
    save(folder / "writer.json", {
        "elapsed_us": elapsed(start), "prior": hash_value(source["prior"]),
        "methods": hash_value(guides), "counts": hash_value(ledger), "process": PROCESS,
    })


def packet(files: Path, arm: str) -> tuple[list[Row], Row, Row]:
    check(len(arm) == 1 and arm in windows.ARMS, "Unknown reader")
    jobs = load(files / "current.json")
    if arm in "GD":
        return jobs, load(files / "methods.json"), {}
    if arm in "MJ":
        return jobs, load(files / "counts.json"), load(files / "lookup.json")
    return jobs, {}, {}


def freeze(files: Path, cases: list[Row]) -> list[Row]:
    stamps = [{"id": r["id"], "prompts": {}, "bodies": {}} for r in cases]
    for arm in windows.ARMS:
        targets, saved, lookup = packet(files, arm)
        for job, capture, original in zip(targets, stamps, cases, strict=True):
            check(job["id"] == original["id"] and job["workflow"] == original["workflow"]
                  and job["signs"] == original["signs"], "Changed current facts")
            prompt = windows.messages(job, arm, saved, lookup)
            digest = prompt_hash(prompt)
            if arm in "FM":
                check(digest == original["prompts"][arm], "Old model input mismatch")
            capture["prompts"][arm] = digest
            capture["bodies"][arm] = hash_value({**WIRE, "messages": prompt})
    return stamps


def prepare(inputs: Path, out: Path) -> None:
    base = load(RESULTS / "positive-inputs.json")
    positive_run = load(RESULTS / "positive.json")
    source = load(RESULTS / "projection-inputs.json")
    check(hash_value(base) == positive_run["study"], "Unexpected prior version")
    pool = answers.verified(inputs / "questions.json", source["inputs"])
    questions = {t["id"]: t for t in pool}
    batch = fresh(out)
    locked = {}
    for held in range(FOLDS):
        fold = batch / str(held)
        fold.mkdir()
        prior = history(held, base["rows"], positive_run["grades"])
        save(fold / "source.json", {"fold": held, "prior": prior})
        subprocess.run(
            [sys.executable, "-B", "-m", "scripts.value.window_pack", "--write", str(fold)],
            timeout=120, check=True,
        )
        # No recipient files containing future tasks exist before that writer exits.
        writer = load(fold / "writer.json")
        dest = fold / "recipient"
        cases = [q for q in base["rows"] if q["fold"] == held]
        tasks = [current(q["id"], questions[q["id"]]) for q in cases]
        hits = {q["id"]: q["hits"] for q in cases}
        check(writer["process"] != PROCESS and writer["prior"] == hash_value(prior)
              and writer["counts"] == base["folds"][str(held)]["digest"]
              and writer["counts"] == hash_value(load(dest / "counts.json"))
              and writer["methods"] == hash_value(load(dest / "methods.json")),
              "Different persisted knowledge")
        save(dest / "current.json", tasks)
        save(dest / "lookup.json", hits)
        locked[str(held)] = {"writer": writer, "current": hash_value(tasks),
                             "lookup": hash_value(hits), "rows": freeze(dest, cases)}
    n = sum(len(v["rows"]) for v in locked.values())
    check(n == 246 and len({v["writer"]["process"] for v in locked.values()}) == FOLDS,
          "Incomplete cross-process transfer")
    save(batch / "windows-inputs.json", {
        "protocol": windows.STUDY, "model": MODEL, "wire": WIRE, "folds": locked,
        "base": hash_value(base), "history": hash_value(positive_run),
    })
    print("Prepared", batch.name, n * len(windows.ARMS), "isolated requests")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.write:
        write(args.write)
    elif args.inputs and args.out:
        prepare(args.inputs, args.out)
    else:
        parser.error("Specify --inputs and --out or --write")


if __name__ == "__main__":
    main()
