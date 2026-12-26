"""Run or audit the predeclared event selection study using a pinned local resolver."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import httpx

from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers, time_study
from scripts.value import calendar_context as ctx
from scripts.value.decisions import Row
from scripts.value.models import Prompt
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import elapsed, fresh

PROMPTS = "08e27e73ed02df867398d3349d305300ccfeaf8bfba7c5a7069e97810503f77b"


def ask(client: httpx.Client, prompt: Prompt, n: int) -> Row:
    letters = ctx.LETTERS[:n] + "X"
    start = perf_counter_ns()
    raw = client.post("/v1/chat/completions", json={
        **answers.OPTIONS, "messages": prompt, "max_tokens": 1,
        "grammar": f"root ::= [{letters}]",
    }, timeout=240).raise_for_status().json()
    took = elapsed(start)
    choice, = raw["choices"]
    usage = raw["usage"]
    return {"reply": choice["message"]["content"], "input_tokens": usage["prompt_tokens"],
            "output_tokens": usage["completion_tokens"], "finish": choice["finish_reason"],
            "elapsed_us": took}


def load_items(study: Row, folder: Path, resolver: Path) -> list[Row]:
    check(study["summary"] == time_study.replay(study, *time_study.sources()),
          "Time study changed")
    lock = study["studies"]["locomo"]
    items = answers.verified(folder / "locomo-inputs.json", lock["inputs"])
    resolve = ctx.load_resolver(resolver)
    chosen = []
    for item, link in zip(items, lock["links"], strict=True):
        check(item["id"] == link["id"], "Date input changed")
        if link["when"]:
            chosen.append(ctx.prepare(item, resolve))
    check(len(chosen) == 160 and sum(bool(r["values"]) for r in chosen) == 116
          and sum(len(r["values"]) for r in chosen) == 182, "Coverage changed")
    check(hash_value([(k, hash_value(p)) for k, p in ctx.schedule(chosen)]) == PROMPTS,
          "Event prompts changed")
    return chosen


def capture(items: list[Row], folder: Path, runtime: Path, weights: Path) -> None:
    save(folder / "assembly.json", {r["id"]: r["assembly_us"] for r in items})
    sizes = {r["id"]: len(r["values"]) for r in items}
    with recipient(runtime, weights, folder) as client, (
        (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n")
    ) as journal:
        for (key, arm), prompt in ctx.schedule(items):
            response = (ask(client, prompt, sizes[key]) if arm == "V"
                        else answers.complete(client, prompt))
            journal.write(canonical({"id": key, "arm": arm, "prompt_sha256": hash_value(prompt),
                                     **response}) + "\n")
            journal.flush()


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--resolver", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    study = json.loads((RESULTS / "time.json").read_bytes())
    items = load_items(study, args.inputs, args.resolver)
    if args.verify_run:
        folder = args.verify_run
    else:
        if not args.out:
            cli.error("New runs require --out")
        folder = fresh(args.out)
        print("Calendar study", folder.name, flush=True)
        capture(items, folder, args.runtime, args.weights)
    timings = json.loads((folder / "assembly.json").read_bytes())
    refs = answers.verified(args.inputs / "locomo-references.json",
                            study["studies"]["locomo"]["references"])
    calls = [json.loads(line) for line in (folder / "calls.jsonl").read_bytes().splitlines()]
    check(timings.keys() == {r["id"] for r in items}, "Incomplete date conversions")
    timed = [{**r, "assembly_us": timings[r["id"]]} for r in items]
    data = {"meta": ctx.META, "study": hash_value(study), "rows": ctx.grade(timed, calls, refs)}
    data["summary"] = ctx.replay(data, study)
    if args.verify_run:
        report = json.loads((RESULTS / "calendar-context.json").read_bytes())
        check(canonical(report) == canonical(data), "Different date capture")
        print(len(calls), "calls verified")
    else:
        save(folder / "calendar-context.json", data)


if __name__ == "__main__":
    main()
