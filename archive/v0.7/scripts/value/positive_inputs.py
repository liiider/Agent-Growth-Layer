"""Replay retained SAG2 ranked articles and store verified patterns in local Mem0."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from benchmark.datasets import batches, verify
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answer_sources, context_sources
from scripts.value import positive as p
from scripts.value.compare_passages import extract
from scripts.value.decisions import Row, prompt_hash
from scripts.value.encoder import encoder
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.memory import AuthenticatedMemory
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.semantic import BGE
from scripts.value.team import elapsed, fresh

PACKAGES = {"mem0ai": "1.0.11", "qdrant-client": "1.20.1"}
META = {"protocol": p.PROTOCOL, "packages": PACKAGES, "encoder": BGE,
        "sag": context_sources.COMMIT, "source": WIKI, "scope": "fold+workflow",
        "top": 3, "infer": False, "rerank": False}


def winner(options: list[str], references: list[str]) -> str:
    seen = [side for side, v in zip(p.SIDES, options, strict=True)
            if answer_scoring.evaluate(v, references)["exact"]]
    return seen[0] if len(seen) == 1 else "neither"


def _index(
    items: list[Row], scope: str, expected: Row,
) -> Row:
    records = {}
    for item in items:
        tag = item["metadata"]["stamp"]
        record = json.loads(item["metadata"]["pattern"])
        check(tag not in records and tag in expected and record == expected[tag]
              and item["user_id"] == scope and item["memory"] == p.relation(record["signs"]),
              "Unmatched memory result")
        records[tag] = record
    return records


def stage(store: Any, held: int, corpus: Row) -> tuple[Row, Row]:
    start = perf_counter_ns()
    loaded = {}
    for task, patterns in sorted(corpus.items()):
        scope = f"f{held}-{task}"
        for key, v in sorted(patterns.items()):
            response = store.add(
                p.relation(v["signs"]), user_id=scope, infer=False,
                metadata={"pattern": json.dumps(v, sort_keys=True), "stamp": key},
            )
            check(len(response["results"]) == 1, "Wrong write count")
        items = store.get_all(user_id=scope, limit=len(patterns))["results"]
        loaded[task] = _index(items, scope, patterns)
    check(loaded == corpus, "Unexpected stored patterns")
    return loaded, {
        "patterns": sum(map(len, loaded.values())), "write_read_us": elapsed(start),
        "digest": hash_value(loaded),
    }


def route(
    store: Any, row: Row, snapshot: Row, question: str, options: list[str],
) -> tuple[Row, Row]:
    scope = f"f{row['fold']}-{row['workflow']}"
    patterns = snapshot.get(row["workflow"], {})
    start = perf_counter_ns()
    returned = store.search(p.relation(row["signs"]), user_id=scope, limit=3, rerank=False)
    found = _index(returned["results"], scope, patterns)
    search_us = elapsed(start)
    hits = list(found)
    picks, times = p.interpret(row, patterns, hits)
    prompts = {"F": p.prompt(row, question, options, []),
               "M": p.prompt(row, question, options, list(found.values()))}
    return prompts, {
        "hits": hits, "search_us": search_us, "picks": picks, "times": times,
        "prompts": {k: prompt_hash(v) for k, v in prompts.items()},
    }


def extract_tasks(root: Path, directory: Path) -> tuple[list[Row], Row, Row]:
    verify(root, WIKI)
    ((docs, cases),) = batches(root, WIKI)
    original = json.loads((RESULTS / "ranking.json").read_bytes())["studies"][WIKI]["rows"]
    keys = json.loads((RESULTS / f"{WIKI}-reading.json").read_bytes())["keys"]
    ranked, audit = context_sources.align(docs, cases, context_sources.load(directory, WIKI))
    context_sources.validate(WIKI, audit)
    records, visible = [], {}
    for i, (case, key, previous) in enumerate(zip(cases, keys, original, strict=True)):
        check(answer_sources.identity(WIKI, case.id) == key, "Changed task order")
        texts = [answer_sources.excerpt(case.question, doc, article=True)[0]
                 for doc in ranked[case.id][:5]]
        start = perf_counter_ns()
        pair = extract(case.question, texts)
        cost = elapsed(start)
        if not pair or not set(pair.signs.values()) & {"lt", "gt"}:
            continue
        records.append({
            "id": key, "index": i, "fold": previous["fold"], "role": pair.role,
            "signs": pair.signs, "workflow": pair.workflow, "expert": pair.expert,
            "source": hash_value(texts), "question": hash_value(case.question), "extract_us": cost,
            "options": [hash_value(answer_scoring.tokenize(v)) for v in pair.options],
        })
        visible[key] = {"question": case.question, "options": list(pair.options)}
    return records, visible, audit


def run(
    store: Any, cases: list[Row], visible: Row, references: Row,
) -> tuple[list[Row], Row, Row]:
    details, folds, prompts = {}, {}, {}
    for held in range(FOLDS):
        _, prior, _, _ = crossfit(held)
        labels = {
            key: winner(visible[key]["options"], references[key])
            for key in (r["id"] for r in cases if r["fold"] in prior)
        }
        loaded, costs = stage(store, held, p.history(held, cases, labels))
        folds[str(held)] = {**costs, "prior": hash_value(labels), "n": len(labels)}
        for task in cases:
            if task["fold"] != held:
                continue
            key = task["id"]
            prompts[key], details[key] = route(store, task, loaded, **visible[key])
    return [{**r, **details[r["id"]]} for r in cases], folds, prompts


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--sag", type=Path, required=True)
    cli.add_argument("--bge", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Memory capture", folder.name, flush=True)
    check({k: version(k) for k in PACKAGES} == PACKAGES, "Unexpected package")
    cases, visible, audit = extract_tasks(args.root, args.sag)
    check(len(cases) == 246, "Changed positive population")
    refs = {answer_sources.identity(WIKI, k): v
            for k, v in answer_sources._answers(WIKI, args.root).items()}
    with encoder(args.runtime, args.bge, folder, BGE) as client:
        memory = AuthenticatedMemory(folder, client)
        try:
            rows, folds, prompts = run(memory.engine, cases, visible, refs)
        finally:
            memory.close()
    truth = {k: {"options": info["options"], "references": refs[k]} for k, info in visible.items()}
    save(folder / "prompts.json", prompts)
    save(folder / "references.json", truth)
    save(folder / "positive-inputs.json", {
        "meta": META, "rows": rows, "folds": folds, "official": audit,
        "prompts": hash_value(prompts), "references": hash_value(truth),
    })
    print(len(rows), "positive tasks", sum(r["patterns"] for r in folds.values()), "patterns")


if __name__ == "__main__":
    main()
