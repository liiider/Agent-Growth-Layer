"""Record a precommitted sequence of letter choices without disclosing current values to Q."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import httpx

from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers
from scripts.value import operator_cache as cache
from scripts.value import operator_scores as scores
from scripts.value.decisions import Row, prompt_hash
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import MODEL, recipient
from scripts.value.team import elapsed, fresh


def ask(client: httpx.Client, event: cache.Request, n: int) -> Row:
    codes = "ABC" if event.kind == "V" else cache.CHOICES
    start = perf_counter_ns()
    raw = client.post("/v1/chat/completions", json={
        **answers.OPTIONS, "messages": event.prompt, "max_tokens": 1,
        "grammar": f"root ::= [{codes}]",
    }, timeout=240).raise_for_status().json()
    took = elapsed(start)
    choice, = raw["choices"]
    letter = choice["message"]["content"]
    check(letter in tuple(codes) and choice["finish_reason"] in ("stop", "length")
          and raw["usage"]["completion_tokens"] == 1, "Unexpected operation response")
    return {
        "key": event.key, "kind": event.kind, "call": n, "prompt": prompt_hash(event.prompt),
        "letter": letter, "input_tokens": raw["usage"]["prompt_tokens"], "output_tokens": 1,
        "elapsed_us": took,
    }


def requests(items: list[Row], inputs: Path) -> tuple[Row, list[cache.Request]]:
    plan = json.loads((RESULTS / "projection-inputs.json").read_bytes())
    questions = answers.verified(inputs / "questions.json", plan["inputs"])
    intents = cache.cues(items, {q["id"]: q for q in questions})
    return intents, scores.schedule(items, intents)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--memory", type=Path, required=True)
    cli.add_argument("--reader", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    memory = json.loads((args.memory / "positive-inputs.json").read_bytes())
    intents, stream = requests(memory["rows"], args.inputs)
    if args.verify_run:
        folder = args.verify_run
    else:
        if not args.out:
            cli.error("New runs require --out")
        folder = fresh(args.out)
        print("Operator run", folder.name, flush=True)
        with recipient(args.runtime, args.weights, folder) as client, (
            (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n")
        ) as journal:
            for i, event in enumerate(stream):
                journal.write(canonical(ask(client, event, i)) + "\n")
                journal.flush()
    calls = [json.loads(line) for line in (folder / "calls.jsonl").read_bytes().splitlines()]
    events = scores.index(stream, calls)
    reader = json.loads((args.reader / "positive.json").read_bytes())
    payload = {
        "protocol": cache.PROTOCOL, "model": MODEL, "memory": hash_value(memory),
        "reader": hash_value(reader["calls"]), "intents": intents, "calls": calls,
    }
    if args.verify_run:
        report = json.loads((RESULTS / "operator-cache.json").read_bytes())
        check(all(report[k] == v for k, v in payload.items()), "Different operator capture")
        check(scores.replay(memory, reader, report) == report["summary"], "Changed cost")
        print(len(calls), "calls verified")
    else:
        payload["decisions"] = scores.choices(memory["rows"], reader, events)
        payload["summary"] = scores.replay(memory, reader, payload)
        save(folder / "operator-cache.json", payload)


if __name__ == "__main__":
    main()
