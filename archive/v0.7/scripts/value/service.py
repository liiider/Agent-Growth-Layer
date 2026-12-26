"""Time an isolated live handover with no trusted endpoint or real business approvals."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from typing import TextIO

from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers
from scripts.value import service_book as books
from scripts.value import service_scoring as scores
from scripts.value.compare_passages import extract
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import SIDES
from scripts.value.robust_study import RESULTS, save
from scripts.value.service_scoring import order
from scripts.value.strong import recipient
from scripts.value.team import elapsed, fresh


def _deliver(item: Row, arm: str, roster: dict[str, books.Active], choose: answers.Choose) -> Row:
    side = reason = revision = None
    start = perf_counter_ns()
    pair = extract(item["question"], item["passages"]["V"]) if arm != "B" else None
    if pair and arm == "E":
        side = pair.expert
    if pair and arm == "G" and pair.workflow in roster:
        result = roster[pair.workflow].suggest(item["id"], pair.role, pair.signs)
        side, reason, revision = result.action, result.reason, result.revision
    if pair and side is not None:
        reply = pair.options[SIDES.index(side)]
        answer = {"reply": reply, "finish": "direct", "input_tokens": 0, "output_tokens": 0,
                  "elapsed_us": 0}
    else:
        answer = choose(answers.render(item, "V"))
    wall = elapsed(start)
    return {**answer, "side": side, "reason": reason, "revision": revision,
            "model_us": answer["elapsed_us"], "elapsed_us": wall}


def record(
    items: list[Row], active: dict[str, books.Active], choose: answers.Choose, stream: TextIO,
) -> None:
    for i, item in enumerate(items, 1):
        stamp = hash_value(answers.render(item, "V"))
        for arm in order(item["id"]):
            reply = _deliver(item, arm, active, choose)
            row = {"id": item["id"], "arm": arm, "prompt_sha256": stamp, **reply}
            stream.write(canonical(row) + "\n")
            stream.flush()
        if i % 25 == 0:
            print("completed", i, flush=True)


def grade(items: list[Row], refs: Row, records: list[Row]) -> list[Row]:
    check({item["id"] for item in items} == refs.keys() and len(refs) == len(items),
          "Different answer bank")
    result = []
    expected = [((r["id"], k), answers.render(r, "V")) for r in items for k in order(r["id"])]
    for request, row in zip(expected, records, strict=True):
        result.append({**answers.mark(request, row, refs), "passages": 5,
                       **{k: row[k] for k in ("side", "reason", "revision", "model_us")}})
    return result


def read(name: str) -> Row:
    return json.loads((RESULTS / (name + ".json")).read_bytes())


def verify_run(inputs: Path, folder: Path) -> int:
    from scripts.value.local_answers import inspect_calls

    lock = read("queue")["studies"][WIKI]
    items = answers.verified(inputs / f"{WIKI}-inputs.json", lock["inputs"])
    refs = answers.verified(inputs / f"{WIKI}-references.json", lock["references"])
    data = answers.verified(folder / "service.json", hash_value(read("service")))
    with (folder / "calls.jsonl").open(encoding="utf8") as stream:
        raw = [json.loads(line) for line in stream]
    check(data["rows"] == grade(items, refs, raw), "Different local responses or timing")
    prompts = (((r["id"], arm), answers.render(r, "V")) for r in items for arm in order(r["id"]))
    return inspect_calls(prompts, raw, data["rows"], refs)


def run(inputs: Path, runtime: Path, weights: Path, folder: Path) -> Row:
    print("Replay", folder.name, flush=True)
    rules = answers.verified(
        RESULTS / "service-roster.json",
        "c02a1144a1723609333d190adec8f275b28df47c3e02ba28d2af9c030993d826",
    )
    lock = read("queue")["studies"][WIKI]
    items = answers.verified(inputs / f"{WIKI}-inputs.json", lock["inputs"])
    check(len(items) == 200 and all(len(it["passages"]["V"]) == 5 for it in items),
          "Expected 200 fixed five-passage questions")
    active: dict[str, books.Active] = {}
    local = folder / "calls.jsonl"
    try:
        for k, v in rules.items():
            active[k] = books.publish(folder / "isolated.db", k, v)
        with (
            recipient(runtime, weights, folder) as client,
            local.open("x", encoding="utf8", newline="\n") as stream,
        ):
            record(items, active, lambda p: answers.complete(client, p), stream)
    finally:
        proofs = {k: books.retire(v) for k, v in active.items()}
    refs = answers.verified(inputs / f"{WIKI}-references.json", lock["references"])
    with local.open(encoding="utf8") as stream:
        graded = grade(items, refs, [json.loads(line) for line in stream])
    data: Row = {"meta": scores.META, "roster": hash_value(rules),
                 "rows": graded, "publications": proofs}
    data["summary"] = scores.replay(data, read("procedures"), read("procedure-scores"), rules)
    save(folder / "service.json", data)
    return data


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--verify-run", type=Path)
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--weights", type=Path)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    args = cli.parse_args()
    if args.verify_run and args.inputs:
        print("Locally verified", verify_run(args.inputs, args.verify_run))
    elif args.prepare and args.out:
        rules = scores.roster(read("procedures"), read("procedure-scores"))
        folder = fresh(args.out)
        save(folder / "service-roster.json", rules)
        print(folder.name, hash_value(rules))
    elif args.weights and args.inputs and args.out:
        data = run(args.inputs, args.runtime, args.weights, fresh(args.out))
        print("Model calls", data["summary"]["models"])
    else:
        cli.error("Use --out with --prepare or --weights and --inputs, or verify a local run.")


if __name__ == "__main__":
    main()
