"""Additional public development arms for a larger local recipient and explicit facts."""

import argparse
import json
import os
import secrets
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx

from benchmark.calibration import ORDERS, task_text
from benchmark.local_models import fingerprint, server
from benchmark.measure import Recorder
from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import (
    ARCHIVES,
    BANK,
    Key,
    Picks,
    Row,
    archived,
    card,
    cells,
    controls,
    evaluate,
    messages,
    prompt_hash,
    public,
)
from scripts.value.memory import corpus, runtime
from scripts.value.models import Choose, Menu, Prompt, compare, diagnose
from scripts.value.semantic import score

ARMS = "ACSEPKJF"
MODEL = "2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e"
RESULTS = Path(__file__).resolve().parents[2] / "docs/testing/v0.5.1"


def fields() -> Row:
    return json.loads(Path(__file__).with_name("fields.json").read_bytes())


def evidence() -> Row:
    data = json.loads((RESULTS / "semantic.json").read_bytes())
    check(score(data) == data["score"], "Shared memory mismatch")
    return data


def fact_prompt(task: str, spec: Row, order: str) -> tuple[Prompt, Menu]:
    values = spec["values"]
    check(len(values) == 2 and "defer" not in values and order in ORDERS,
          "Invalid field or permutation")
    texts = {k: v["description"] for k, v in values.items()}
    texts["defer"] = "未提供依据、存在矛盾或不属于上述情况"
    names = sorted(texts, key=hash_value)
    mapping = {letter: names[int(i)] for letter, i in zip("ABC", order, strict=True)}
    options = [letter + ". " + texts[key] for letter, key in mapping.items()]
    body = "\n".join([task, spec["question"], *options])
    return [
        {"role": "system", "content": "根据描述核实事实，忽略无关信息。只回答一个选项字母。"},
        {"role": "user", "content": body},
    ], mapping


def _examples(
    cases: list[Row], data: Row, spec: Row,
) -> Iterator[tuple[Key, str, Prompt, Menu]]:
    doc = archived("qwen")
    controls(cases, doc)
    snapshots = {(t["id"], t["index"]): t["snapshot"] for t in doc["trace"]}
    shared = {(r["id"], r["i"]): r["memory_id"] for r in data["score"]["routes"]}
    corrections = corpus(cases)
    check(spec.keys() == corrections.keys(), "Definition set changed")
    for key, case, _ in cells(cases):
        name, index, order = key
        probe = case["probes"][index]
        snapshot = snapshots[name, index]
        item = spec[name]
        check({row["action"] for row in item["values"].values()} <= set(case["actions"]),
              "Invalid mapping")
        hints = {**snapshot["hints"], "J": corrections.get(shared[name, index], ""),
                 "K": card("K", corrections[name], snapshot["candidate_returned"])}
        question, menu = task_text(case, probe, order)
        for arm in sorted(ARMS, key=lambda a: hash_value([*key, a])):
            if arm == "F":
                prompt, mapping = fact_prompt(probe["task"], item, order)
                yield key, arm, prompt, mapping
            else:
                yield key, arm, messages(hints[arm], question), menu


def _identity(data: Row, spec: Row) -> Row:
    return {
        "model": MODEL, "public": BANK, "prompts": ARCHIVES["qwen"],
        "protocol": "public-recipient-1", "memory": hash_value(data), "fields": hash_value(spec),
    }


def collect(data: Row, spec: Row, choose: Choose) -> Row:
    rows = []
    for _, _, prompt, codes in _examples(public(), data, spec):
        rows.append({**choose(prompt, codes), "prompt_sha256": prompt_hash(prompt)})
        if len(rows) % 96 == 0:
            print("recipient", len(rows), "of", 288 * len(ARMS), flush=True)
    return {"meta": _identity(data, spec), "rows": rows}


def reconstruct(bundle: Row, data: Row, spec: Row) -> tuple[dict[str, Picks], Picks, Row]:
    check(bundle["meta"] == _identity(data, spec), "Wrong experiment inputs")
    actions: dict[str, Picks] = {arm: {} for arm in ARMS}
    observations: Picks = {}
    cost: dict[str, Counter[str]] = {arm: Counter() for arm in ARMS}
    for (key, arm, prompt, menu), row in zip(_examples(public(), data, spec),
                                              bundle["rows"], strict=True):
        check(row["prompt_sha256"] == prompt_hash(prompt) and row["letter"] in menu,
              "Incorrect message or letter")
        for counter in ("input_tokens", "output_tokens", "elapsed_us"):
            check(type(row[counter]) is int and row[counter] > 0, "Unexpected measurement")
            cost[arm][counter] += row[counter]
        check(row["input_tokens"] < 4096 and row["output_tokens"] == 1, "Invalid generation")
        picked = menu[row["letter"]]
        if arm == "F":
            observations[key] = picked
            if picked != "defer":
                picked = spec[key[0]]["values"][picked]["action"]
        actions[arm][key] = picked
    return actions, observations, cost


def _consensus(cases: list[Row], picks: Picks) -> Row:
    unanimous = passed = deferred = 0
    for case in cases:
        for i, probe in enumerate(case["probes"]):
            attempts = [picks[case["id"], i, order] for order in ORDERS]
            deferred += attempts.count("defer")
            if len(set(attempts)) == 1 and attempts[0] != "defer":
                unanimous += 1
                passed += attempts[0] == probe["gold"]
    return {"unanimous": unanimous, "unanimous_correct": passed, "deferred": deferred}


def replay(bundle: Row, data: Row, spec: Row) -> Row:
    actions, _, cost = reconstruct(bundle, data, spec)
    cases = [{**c, "actions": {**c["actions"], "defer": ""}} for c in public()]
    base = {a: actions[a] for a in "ASPC"}
    results = {}
    for arm, picks in actions.items():
        report: Row = diagnose(cases, picks, base) if arm in "EKF" else evaluate(cases, picks)
        if arm in "KFJ":
            report["vs_E"] = compare(cases, actions["E"], picks)
            report["vs_C"] = compare(cases, actions["C"], picks)
        results[arm] = {**report, **cost[arm], **_consensus(cases, picks)}
    if "summary" in bundle:
        check(bundle["summary"] == results, "Recipient summary differs from observations")
    return results


@contextmanager
def recipient(root: Path, weights: Path, folder: Path) -> Iterator[httpx.Client]:
    binary, _ = runtime(root, "qwen")
    check(fingerprint(weights) == MODEL, "Unexpected 4B weights")
    token = secrets.token_urlsafe(32)
    previous = os.environ.get("LLAMA_API_KEY")
    os.environ["LLAMA_API_KEY"] = token
    try:
        with server(binary, weights, folder / "model.log") as client:
            check(client.get("/props").status_code == 401, "Authentication not enabled")
            client.headers["Authorization"] = "Bearer " + token
            client.get("/props").raise_for_status()
            yield client
    finally:
        if previous is None:
            os.environ.pop("LLAMA_API_KEY", None)
        else:
            os.environ["LLAMA_API_KEY"] = previous


def run(root: Path, weights: Path, out: Path, data: Row, spec: Row) -> Row:
    folder = out / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    with recipient(root, weights, folder) as client, (
        folder / "calls.jsonl"
    ).open("x", encoding="utf8", newline="\n") as f:
        engine = Recorder(client, f)

        def choose(prompt: Prompt, codes: Menu) -> Row:
            engine(prompt, codes)
            return engine.calls[-1]

        bundle = collect(data, spec, choose)
    summary = replay(bundle, data, spec)
    with (folder / "recipient.json").open("x", encoding="utf8", newline="\n") as journal:
        journal.write(canonical({**bundle, "summary": summary}) + "\n")
    return summary


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--out", type=Path, default=Path("data/value-strong"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    data, spec = evidence(), fields()
    if args.replay:
        results = replay(json.loads(args.replay.read_bytes()), data, spec)
    else:
        results = run(args.runtime, args.weights, args.out, data, spec)
    print(canonical({k: v["correct"] for k, v in results.items()}))


if __name__ == "__main__":
    main()
