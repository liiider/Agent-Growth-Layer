"""Record and replay one-correction measurements. Only dev uses the public question bank."""

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO
from uuid import uuid4

import httpx

from benchmark.blind import reviewed_cases
from benchmark.calibration import collect, score
from benchmark.linkage import audit_database
from benchmark.local_models import fingerprint, server
from benchmark.protocol import HERE, canonical, check, hash_value, sha, take, unpack
from benchmark.recount import check_conditions, read_document, recount, verify_document
from benchmark.registry import application, identity, locked

Row = dict[str, Any]


class Recorder:
    """Capture the actual constrained letter before translating it into an action."""

    def __init__(self, client: httpx.Client, journal: TextIO | None = None):
        self.client = client
        self.calls: list[Row] = []
        self.journal = journal

    def __call__(self, messages: list[dict[str, str]], codes: dict[str, str]) -> str:
        begin = time.perf_counter_ns()
        try:
            result = self.client.post("/v1/chat/completions", json={
                "model": "local", "messages": messages, "temperature": 0, "seed": 42,
                "max_tokens": 1, "cache_prompt": False, "grammar": "root ::= [ABC]",
            }).raise_for_status().json()
            elapsed = (time.perf_counter_ns() - begin) // 1000
            choice = result["choices"][0]["message"]["content"]
            usage = result["usage"]
            tokens = usage["prompt_tokens"]
            generated = usage["completion_tokens"]
            check(len(result["choices"]) == 1 and choice in codes and type(generated) is int
                  and generated == 1 and type(tokens) is int and 0 < tokens < 4096,
                  "Unexpected response")
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
            # The legacy callback catches HTTPError and ValueError and keeps going.
            raise RuntimeError(f"Invalid decision at call {len(self.calls)}") from exc
        observation = {"letter": choice, "elapsed_us": elapsed, "input_tokens": tokens,
                       "output_tokens": generated}
        if self.journal is not None:
            event = {**observation, "call": len(self.calls),
                     "prompt_sha256": sha(json.dumps(messages, ensure_ascii=False).encode())}
            self.journal.write(canonical(event) + "\n")
            self.journal.flush()
        self.calls.append(observation)
        return codes[choice]


def encode(trials: list[Row], calls: list[Row]) -> list[Row]:
    """Preserve the raw record while storing each shared prompt snapshot only once."""
    index: dict[tuple[str, int], Row] = {}
    i = 0
    for trial in trials:
        item = (trial["id"], trial["index"])
        row = index.setdefault(item, {
            "id": item[0], "index": item[1], "answers": {}, "snapshot": trial["snapshot"],
        })
        order = trial["order"]
        check(row["snapshot"] == trial["snapshot"] and order not in row["answers"], "Trial drift")
        batch = {}
        for arm, decision in trial["arms"].items():
            check(i < len(calls), "Missing raw call")
            batch[arm] = {**decision, **calls[i], "call": i}
            i += 1
        row["answers"][order] = batch
    check(i == len(calls), "Orphaned calls")
    return list(index.values())


def document(cases: list[Row], meta: Row, trials: list[Row], calls: list[Row]) -> Row:
    reference = score(cases, trials)
    trace = encode(trials, calls)
    result = recount(cases, trace)
    check(result["score"] == reference, "Independent score differs from calibration scorer")
    return {"meta": meta, "trace": trace, "result": result}


def _save(path: Path, payload: Row) -> None:
    with path.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(canonical(payload) + "\n")


def run(folder: Path, cases: list[Row], binary: Path, model: Path, meta: Row) -> Row:
    folder.mkdir(parents=True, exist_ok=False)
    _save(folder / "plan.json", meta)
    rec = None
    try:
        journal = folder / "events.jsonl"
        with (
            server(binary, model, folder / "model.log") as http,
            journal.open("x", encoding="utf8", newline="\n") as events,
        ):
            rec = Recorder(http, events)
            trials = collect(cases, rec, folder / "study.db")
        check(application() == meta["app_sha256"], "Application changed during the run")
        fixed = locked()["training"]
        doc = document(cases, meta, trials, rec.calls)
        audit_database(folder / "study.db", cases, doc["trace"], fixed)
        verify_journal(journal, doc["trace"])
        path = folder / "evidence.json"
        _save(path, doc)
        result = verify_document(read_document(path), cases, meta)
        _save(folder / "result.json", result)
        return result
    except (Exception, KeyboardInterrupt) as exc:
        _save(folder / "invalid.json", {"error": type(exc).__name__,
                                       "recorded_calls": len(rec.calls) if rec else 0})
        raise


def verify_journal(path: Path, trace: list[Row]) -> None:
    events = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    choices = [decision for row in trace for batch in row["answers"].values()
               for decision in batch.values()]
    for event, choice in zip(events, sorted(choices, key=lambda v: v["call"]), strict=True):
        check(canonical(event) == canonical({
            k: v for k, v in choice.items() if k not in ("error", "action")
        }), "Journal and recorded decisions disagree")


def runtime(root: Path, spec: Row, target: str | None) -> tuple[Path, dict[str, Path]]:
    binary = root / "llama" / "llama-server.exe"
    fixed = spec["inference"]
    check(fingerprint(binary) == fixed["server_sha256"], "Unexpected runtime")
    dlls = {p.name: fingerprint(p) for p in binary.parent.glob("*.dll")}
    check(hash_value(dlls) == fixed["libraries_sha256"], "Unexpected runtime libraries")
    targets = {}
    for item in fixed["models"]:
        if target and item["id"] != target:
            continue
        model = root / (item["id"] + ".gguf")
        check(fingerprint(model) == item["sha256"], "Unexpected model weights")
        targets[item["id"]] = model
    check(len(targets) == (1 if target else 2), "Missing target model")
    return binary, targets


def release_verdict(folder: Path, cases: list[Row], spec: Row, build: str) -> Row:
    """A partial, mixed or public run can never be scored as a release."""
    models = [item["id"] for item in spec["inference"]["models"]]
    docs = [read_document(folder / name / "evidence.json") for name in models]
    results = [verify_document(doc, cases, identity(spec, name, "holdout", build))
               for name, doc in zip(models, docs, strict=True)]
    check_conditions(docs)
    qualified = all(all(r["checks"].values()) for r in results)
    return {"app_sha256": build, "models": models, "qualified": qualified}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["dev", "release"])
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--model", choices=["qwen", "gemma"])
    parser.add_argument("--consume-once", help="Private pack digest, release only")
    args = parser.parse_args()
    if args.mode == "dev" and (not args.model or args.consume_once):
        parser.error("dev requires a single --model and no release options")
    if args.mode == "release" and (args.model or not args.consume_once):
        parser.error("release evaluates both models and requires --consume-once")
    spec = locked()
    fixed = spec["training"]
    for name in ("retrieval_strategy", "retrieval_limit", "prompt_budget"):
        os.environ["AGL_" + name.upper()] = str(fixed[name])
    os.environ["AGL_LLM_PROVIDER"] = "deterministic"
    os.environ["AGL_AUDIT_TOKEN"] = ""
    binary, targets = runtime(args.runtime, spec, args.model)
    public = reviewed_cases()
    root = HERE.parent / "data"
    build = application()
    if args.mode == "dev":
        folder = root / "growth" / uuid4().hex
        cases, split = public, "development"
    else:
        private = root / "agl-private" / "h1"
        meta = json.loads((HERE / "holdout.json").read_text(encoding="utf8"))
        folder = private / "results"
        check(not folder.exists(), "Prior release outputs exist")
        plan = {"app_sha256": build, "targets": list(targets), "protocol": hash_value(spec),
                "opened_utc": datetime.now(UTC).isoformat()}
        payload = take(private, meta, args.consume_once, plan)
        cases, split = unpack(payload, meta, public), "holdout"
    print(folder, flush=True)
    for name, path in targets.items():
        check(application() == build, "Different application for second model")
        info = identity(spec, name, split, build)
        check(hash_value(cases) == info["bank_sha256"], "Different bank")
        result = run(folder / name, cases, binary, path, info)
        runtime(args.runtime, spec, name)
        print(name, result["score"]["E-S"], flush=True)
    if split == "holdout":
        _save(folder / "verdict.json", release_verdict(folder, cases, spec, build))


if __name__ == "__main__":
    main()
