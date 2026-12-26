"""One new recipient and model server per fold and condition. No answer file is used."""

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from time import perf_counter_ns

import httpx

from benchmark.measure import Recorder
from benchmark.protocol import canonical, check, hash_value
from scripts.value import positive, windows
from scripts.value import window_pack as pack
from scripts.value.decisions import Row, prompt_hash
from scripts.value.evidence import FOLDS
from scripts.value.models import Prompt
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import elapsed, fresh


class Audit:
    """Match the final HTTP request against one current task without recording headers."""

    def __init__(self) -> None:
        self.expected = ""
        self.actual = ""

    def expect(self, prompt: Prompt) -> None:
        check(not self.expected and not self.actual
              and [m["role"] for m in prompt] == ["system", "user"]
              and all(m.keys() == {"role", "content"} for m in prompt), "Unexpected chat state")
        self.expected = hash_value({**pack.WIRE, "messages": prompt})

    def check_request(self, request: httpx.Request) -> None:
        check(bool(self.expected) and not self.actual and request.method == "POST"
              and request.url.host == "127.0.0.1"
              and request.url.raw_path == b"/v1/chat/completions", "Unexpected HTTP request")
        body = json.loads(request.content)
        check(body["cache_prompt"] is False and hash_value(body) == self.expected,
              "Unapproved content or retained chat state")
        self.actual = hash_value(body)

    def finish(self) -> str:
        check(self.actual == self.expected and bool(self.expected), "Missing wire inspection")
        digest = self.actual
        self.expected = self.actual = ""
        return digest


def observe(client: httpx.Client) -> Callable[[Prompt], Row]:
    watcher = Audit()
    client.event_hooks["request"].append(watcher.check_request)
    recorder = Recorder(client)

    def call(prompt: Prompt) -> Row:
        watcher.expect(prompt)
        recorder(prompt, positive.CODES)
        return {**recorder.calls[-1], "prompt": prompt_hash(prompt), "body": watcher.finish()}

    return call


def receive(files: Path, folder: Path, arm: str, runtime: Path, weights: Path) -> None:
    folder.mkdir()
    start = perf_counter_ns()
    tasks, stored, lookup = pack.packet(files, arm)
    loaded = elapsed(start)
    before = perf_counter_ns()
    with recipient(runtime, weights, folder) as client, (
        (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n")
    ) as stream:
        startup = elapsed(before)
        invoke = observe(client)
        for task in tasks:
            begin = perf_counter_ns()
            prompt = windows.messages(task, arm, stored, lookup)
            prep = elapsed(begin)
            call = {"id": task["id"], "prep_us": prep, **invoke(prompt)}
            stream.write(canonical(call) + "\n")
            stream.flush()
    save(folder / "reader.json", {
        "process": pack.PROCESS, "boot_us": startup, "load_us": loaded, "total_us": elapsed(start),
        "current": hash_value(tasks), "saved": hash_value(stored), "lookup": hash_value(lookup),
    })


def groups() -> list[tuple[str, str]]:
    return [(str(f), k) for f in range(FOLDS)
            for k in sorted(windows.ARMS, key=lambda a: hash_value([windows.STUDY, f, a]))]


def captured(folder: Path, lock: Row, arm: str) -> Row:
    meta = pack.load(folder / "reader.json")
    calls = [json.loads(v) for v in (folder / "calls.jsonl").read_bytes().splitlines()]
    validate(meta, calls, lock, arm)
    return {"reader": meta, "calls": calls}


def validate(meta: Row, calls: list[Row], lock: Row, arm: str) -> None:
    writer = lock["writer"]
    method = "methods" if arm in "GD" else "counts" if arm in "MJ" else None
    check(meta["current"] == lock["current"] and meta["process"] != writer["process"]
          and meta["saved"] == (writer[method] if method else hash_value({}))
          and meta["lookup"] == (lock["lookup"] if arm in "MJ" else hash_value({})),
          "Wrong receipt or reader")
    used = meta["load_us"] + meta["boot_us"]
    for q, row in zip(lock["rows"], calls, strict=True):
        check(row["id"] == q["id"] and row["prompt"] == q["prompts"][arm]
              and row["body"] == q["bodies"][arm] and row["letter"] in positive.CODES
              and row["output_tokens"] == 1 and 0 < row["input_tokens"] < 4096
              and row["prep_us"] > 0 and row["elapsed_us"] > 0, "Changed chat or invalid usage")
        used += row["prep_us"] + row["elapsed_us"]
    check(meta["boot_us"] > 0 and meta["load_us"] > 0 and used <= meta["total_us"],
          "Inconsistent recipient time")


def match_inputs(frozen: Row, plan: Row) -> None:
    """Allow new writer instances while fixing every input and prompt fingerprint."""
    normalized = {}
    for fold, data in plan["folds"].items():
        check(fold in frozen["folds"], "Unrecognized held-out fold")
        old = frozen["folds"][fold]["writer"]
        writer = data["writer"]
        check(type(writer["elapsed_us"]) is int and writer["elapsed_us"] > 0
              and bool(writer["process"]), "Missing writer record")
        stable = {**writer, "elapsed_us": old["elapsed_us"], "process": old["process"]}
        normalized[fold] = {**data, "writer": stable}
    check(hash_value({**plan, "folds": normalized}) == hash_value(frozen),
          "Different staged transfer")


def run(inputs: Path, path: Path, runtime: Path, weights: Path | None) -> Row:
    plan = pack.load(inputs / "windows-inputs.json")
    match_inputs(pack.load(RESULTS / "windows-inputs.json"), plan)
    trials = {}
    for fold, arm in groups():
        label = fold + arm
        files = inputs / fold / "recipient"
        destination = path / label
        if weights:
            subprocess.run(
                [sys.executable, "-B", "-m", "scripts.value.window_run",
                 "--inputs", str(files), "--out", str(destination), "--arm", arm,
                 "--weights", str(weights), "--runtime", str(runtime)],
                timeout=1800, check=True,
            )
        trials[label] = captured(destination, plan["folds"][fold], arm)
        print("new window", label, len(trials[label]["calls"]), flush=True)
    return {"study": hash_value(plan), "trials": trials}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--arm", choices=list(windows.ARMS))
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    if args.verify_run:
        recorded = run(args.inputs, args.verify_run, args.runtime, None)
        check(recorded == pack.load(args.verify_run / "windows.json"), "Different run")
    elif not args.out:
        cli.error("Output directory required")
    elif args.arm:
        receive(args.inputs, args.out, args.arm, args.runtime, args.weights)
    else:
        out = fresh(args.out)
        print("Cross-window run", out.name, flush=True)
        save(out / "windows.json", run(args.inputs, out, args.runtime, args.weights))


if __name__ == "__main__":
    main()
