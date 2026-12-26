"""Prepare the comparison study without reading recipients' short answers or grading files."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, batches, verify
from benchmark.protocol import canonical, check, hash_value
from scripts.value import answer_sources, answers
from scripts.value import procedures as ops
from scripts.value.answer_scoring import evaluate, tokenize
from scripts.value.candidates import retrieve
from scripts.value.compare_passages import Words, extract, words
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE

WIKI, HOT = "2wikimultihopqa", "hotpotqa"
TRIALS = {
    "main": (WIKI, "effect", "S", 400), "main_m": (WIKI, "effect", "M", 400),
    "next": (WIKI, "queue", "V", 200), "next_m": (WIKI, "queue", "M", 200),
    "hot": (HOT, "answers", "S", 100), "hot_b": (HOT, "adaptive", "B", 100),
}
SOURCES = ("answers", "adaptive", "effect", "queue")
DEFINITION = hash_value([TRIALS, ops.REVISION])


def title_keys(passages: list[str]) -> set[Words]:
    return {words(d.partition("\n")[0]) for d in passages}


def observe(item: Row, worker: str, reference: list[str], excluded: set[Words]) -> Row:
    docs = item["passages"]["S"]
    row: Row = {"id": item["id"], "worker": worker, "overlap": bool(title_keys(docs) & excluded)}
    pair = extract(item["question"], docs)
    if pair:
        correct = [key for key, title in zip(ops.SIDES, pair.options, strict=True)
                   if evaluate(title, reference)["exact"]]
        row.update(workflow=pair.workflow, role=pair.role, signs=pair.signs,
                   winner=correct[0] if len(correct) == 1 else "neither")
    return row


def prepare(items: list[Row], arm: str) -> tuple[list[Row], Row, int]:
    rows, vault = [], {}
    start = perf_counter_ns()
    pairs = [extract(item["question"], item["passages"][arm]) for item in items]
    cost = elapsed(start)
    for item, pair in zip(items, pairs, strict=True):
        identifier = item["id"]
        row: Row = {"id": identifier, "prompt": hash_value(answers.render(item, arm))}
        if pair:
            options = dict(zip(ops.SIDES, pair.options, strict=True))
            row.update(workflow=pair.workflow, role=pair.role, signs=pair.signs, expert=pair.expert,
                       options={k: hash_value(tokenize(v)) for k, v in options.items()})
            vault[identifier] = options
        rows.append(row)
    return rows, vault, cost


def _digest(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def validate(row: Row, *, training: bool) -> None:
    fields = {"id", "worker", "overlap"} if training else {"id", "prompt"}
    check(_digest(row["id"]), "Invalid question")
    if training:
        check(type(row["overlap"]) is bool and row["worker"] in ops.WORKERS, "Invalid history")
    else:
        check(_digest(row["prompt"]), "Invalid prompt")
    if "workflow" in row:
        fields.update(("workflow", "role", "signs"))
        check(_digest(row["workflow"]) and row["role"] in ops.ROLES
              and row["signs"].keys() <= set(ops.FIELDS)
              and all(s in ("lt", "gt", "eq") for s in row["signs"].values()), "Invalid facts")
        if training:
            fields.add("winner")
            check(row["winner"] in (*ops.SIDES, "neither"), "Invalid choice")
        else:
            fields.update(("options", "expert"))
            check(row["expert"] in (*ops.SIDES, None) and row["options"].keys() == set(ops.SIDES)
                  and all(_digest(v) for v in row["options"].values()), "Invalid title options")
    check(row.keys() == fields, "Unexpected field")


def _history(root: Path, excluded: set[Words]) -> tuple[list[Row], list[Words]]:
    baseline = json.loads(BASELINE.read_bytes())["datasets"][WIKI]
    check(verify(root, WIKI) == baseline["sha256"], "Different public corpus")
    (docs, records), = batches(root, WIKI)
    questions = {r.id: r.question for r in records if not r.skip}
    check(len(questions) == 1000, "Wrong public count")
    ids = answer_sources.select(WIKI, list(questions), count=1000)
    selected = ids[:200] + ids[800:]
    # The original file also holds the future questions. Select IDs before reading annotations.
    chosen = set(selected)
    refs = {str(r["_id"]): [str(r["answer"])]
            for r in json.loads((root / FILES[WIKI][0]).read_bytes()) if str(r["_id"]) in chosen}
    check(refs.keys() == chosen, "Incomplete comparison history")
    earlier = [questions[key] for key in selected]
    pools = retrieve(WIKI, docs, earlier)
    history = []
    for i, (key, question, pool) in enumerate(zip(selected, earlier, pools, strict=True)):
        docs_seen = [answer_sources.excerpt(question, docs[j], article=True)[0]
                     for j in pool.order["linked"][:5]]
        item = {"id": answer_sources.identity(WIKI, key), "question": question,
                "passages": {"S": docs_seen}}
        history.append(observe(item, ops.WORKERS[i // 100], refs[key], excluded))
    return history, [words(q) for q in earlier]


def controls() -> Row:
    return {k: json.loads((RESULTS / (("robustness" if k == "answers" else k)
                                        + ".json")).read_bytes())["studies"] for k in SOURCES}


def check_sample(payload: Row, studies: Row) -> None:
    check(payload["definition"] == DEFINITION and payload["trials"].keys() == TRIALS.keys(),
          "Unexpected comparison trials")
    history = payload["history"]
    history_ids = [r["id"] for r in history]
    check(len(history) == 400 and history_ids == sorted(history_ids)
          and hash_value(history_ids[:100]) == studies["answers"][WIKI]["selected"]
          and history_ids[100:200] == [r["id"] for r in studies["adaptive"][WIKI]["links"]],
          "Different comparison history")
    for i, row in enumerate(history):
        validate(row, training=True)
        check(row["worker"] == ops.WORKERS[i // 100], "Changed worker")
    for name, (source, stage, _, size) in TRIALS.items():
        control = studies[stage][source]
        records = payload["trials"][name]
        ids = [r["id"] for r in records]
        for row in records:
            validate(row, training=False)
        expected = control["selected"] if stage == "answers" else hash_value(
            [r["id"] for r in control["links"]]
        )
        check(hash_value(ids) == expected and len(ids) == size, "Different comparison subset")
    ids = history_ids[:200]
    for name in ("main", "next"):
        ids.extend(r["id"] for r in payload["trials"][name])
    ids.extend(history_ids[200:])
    check(len(set(ids)) == 1000 and ids == sorted(ids), "Overlapping 2Wiki questions")
    ids.extend(r["id"] for n in ("hot", "hot_b") for r in payload["trials"][n])
    check(len(set(ids)) == 1200, "Duplicate cross-source questions")


def replay(payload: Row, studies: Row) -> Row:
    check_sample(payload, studies)
    history = payload["history"]
    predictions, plans, _ = ops.predict(history, payload["trials"])
    check(canonical(payload["plans"]) == canonical(plans)
          and payload["choices"] == hash_value(predictions), "Different receipt or choice")
    timing = payload["timing"]
    check(all(type(x) is int and x > 0 for x in [timing["fit_us"], timing["prepare_us"],
              *[timing[k][n] for k in ("read_us", "apply_us") for n in TRIALS]]),
          "Missing preparation costs")
    return predictions


def capture(root: Path, sources: dict[str, Path], folder: Path) -> Row:
    studies = controls()
    inputs, vault, trials, durations = {}, {}, {}, {}
    for name, (source, stage, arm, _) in TRIALS.items():
        items = answers.verified(sources[stage] / f"{source}-inputs.json",
                                 studies[stage][source]["inputs"])
        inputs[name] = items
        # The B control in the adaptive trial uses the full fixed top five.
        trials[name], vault[name], durations[name] = prepare(items, "S" if arm == "B" else arm)
    excluded = {t for r in inputs["main"] for t in title_keys(r["passages"]["S"])}
    start = perf_counter_ns()
    history, previous = _history(root, excluded)
    prep = elapsed(start)
    questions = [words(row["question"]) for name in ("main", "next", "hot", "hot_b")
                 for row in inputs[name]]
    check(len(set(previous + questions)) == 1200, "Repeated question text")
    predictions, plans, timing = ops.predict(history, trials)
    payload = {"definition": DEFINITION, "history": history, "trials": trials, "plans": plans,
               "timing": {**timing, "prepare_us": prep, "read_us": durations},
               "choices": hash_value(predictions)}
    check(replay(payload, studies) == predictions, "Comparison predictions differ")
    save(folder / "local-titles.json", vault)
    save(folder / "procedures.json", payload)
    return payload


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    for stage in SOURCES:
        cli.add_argument("--" + stage, type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Prepare", folder.name, flush=True)
    trial = capture(args.root, {k: getattr(args, k) for k in SOURCES}, folder)
    print("Locked", trial["choices"])


if __name__ == "__main__":
    main()
