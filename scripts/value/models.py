"""Matched local inference on the public V2.1.1 development bank, never a release score."""

import argparse
import json
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import uuid4

from benchmark.calibration import task_text
from benchmark.measure import Recorder
from benchmark.protocol import canonical, check, hash_value, qualification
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
from scripts.value.loopback import session
from scripts.value.memory import corpus, runtime, verify

ARMS = "MLK"
Prompt = list[dict[str, str]]
Menu = dict[str, str]
Choose = Callable[[Prompt, Menu], Row]


def examples(cases: list[Row], memory: Row, doc: Row) -> Iterator[tuple[Key, str, Prompt, Menu]]:
    verify(cases, memory)
    source = {(r["id"], r["i"]): r["single"]["key"] for r in memory["rows"]}
    table = {(r["id"], r["index"]): r["snapshot"] for r in doc["trace"]}
    texts = corpus(cases)
    for key, case, _ in cells(cases):
        name, index, order = key
        snapshot = table[name, index]
        written = snapshot["hints"]["C"]
        check(texts[name] == written and (written in snapshot["hints"]["E"])
              == snapshot["candidate_returned"], "Candidate mismatch")
        question, codes = task_text(case, case["probes"][index], order)
        for arm in sorted(ARMS, key=lambda a: hash_value([*key, a])):
            if arm == "M":
                hint = texts.get(source[name, index], "")
            else:
                hint = card(arm, written, snapshot["candidate_returned"])
            yield key, arm, messages(hint, question), codes


def _identity(model: str, memory: Row) -> Row:
    check(model in ARCHIVES, "Unknown model")
    return {"bank": BANK, "model": model, "controls": ARCHIVES[model],
            "memory": hash_value(memory), "protocol": "advisory-public-1"}


def sample(model: str, memory: Row, choose: Choose) -> Row:
    doc, cases = archived(model), public()
    controls(cases, doc)
    rows: list[Row] = []
    for _, _, prompt, codes in examples(cases, memory, doc):
        rows.append({**choose(prompt, codes), "prompt_sha256": prompt_hash(prompt)})
        if len(rows) % 72 == 0:
            print(model, len(rows), "of 864", flush=True)
    return {"meta": _identity(model, memory), "rows": rows}


def compare(cases: list[Row], before: Picks, after: Picks) -> Row:
    changes: Counter[str] = Counter()
    gain = loss = fixes = new = 0
    for key, case, gold in cells(cases):
        won, lost = after[key] == gold, before[key] == gold
        changes[key[0]] += int(won) - int(lost)
        gain += won and not lost
        loss += lost and not won
        if gold == case["target"]:
            fixes += won and before[key] == case["default"]
            new += lost and after[key] == case["default"]
    return {"gained": gain, "lost": loss, "fixed": fixes, "correct_to_repeat": new,
            "wins": sum(v > 0 for v in changes.values()), "per_rule": dict(changes)}


def diagnose(cases: list[Row], actions: Picks, old: dict[str, Picks]) -> Row:
    result = evaluate(cases, actions)
    base = {arm: evaluate(cases, old[arm]) for arm in "ASP"}
    delta = compare(cases, old["S"], actions)
    checks = qualification(
        rules=len(cases), net=delta["gained"] - delta["lost"], wins=delta["wins"],
        exception_delta=result["exception"] - base["S"]["exception"],
        exception_raw=result["exception"] - base["A"]["exception"],
        repeats_avoided=base["S"]["repeated"] - result["repeated"],
        stable_rules=result["stable_rules"],
        transfer_delta=result["transfer"] - base["S"]["transfer"],
        net_repairs=delta["fixed"] - delta["correct_to_repeat"],
        net_raw=result["correct"] - base["A"]["correct"],
        net_placebo=result["correct"] - base["P"]["correct"],
    )
    return {**result, "checks": checks, "vs": {
        arm: compare(cases, reference, actions) for arm, reference in old.items()
    }}


def replay(bundle: Row, memory: Row) -> Row:
    model = bundle["meta"]["model"]
    check(bundle["meta"] == _identity(model, memory), "Mismatched model, memory or split")
    cases, doc = public(), archived(model)
    old = controls(cases, doc)
    totals: dict[str, Counter[str]] = {a: Counter() for a in ARMS}
    actions: dict[str, Picks] = {a: {} for a in ARMS}
    same = flipped = 0
    expected = examples(cases, memory, doc)
    for (key, arm, prompt, codes), row in zip(expected, bundle["rows"], strict=True):
        check(set(row) == {"prompt_sha256", "letter", "input_tokens",
                           "output_tokens", "elapsed_us"}
              and prompt_hash(prompt) == row["prompt_sha256"] and row["letter"] in codes,
              "Raw response or message mismatch")
        for k in ("input_tokens", "output_tokens", "elapsed_us"):
            check(type(row[k]) is int and row[k] > 0, "Invalid cost")
            totals[arm][k] += row[k]
        check(row["output_tokens"] == 1 and row["input_tokens"] < 4096, "Invalid token counts")
        actions[arm][key] = codes[row["letter"]]
        if arm == "M" and prompt[0]["content"] == messages(
            corpus(cases)[key[0]], prompt[1]["content"]
        )[0]["content"]:
            same += 1
            flipped += actions[arm][key] != old["C"][key]
    report = {arm: {**evaluate(cases, picks), **doc["result"]["arms"][arm]}
              for arm, picks in old.items()}
    for arm in ARMS:
        refs = old if arm == "M" else {**old, "M": actions["M"]}
        report[arm] = {**diagnose(cases, actions[arm], refs), **totals[arm]}
    report["M"]["identical_to_C"] = same
    report["M"]["disagreement"] = flipped
    if "summary" in bundle:
        check(bundle["summary"] == report, "Disagreement with published report")
    return report


def run(model: str, memory: Row, root: Path, out: Path) -> Row:
    binary, weights = runtime(root, model)
    folder = out / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    with session(binary, weights, folder / "model.log") as client, (
        folder / "events.jsonl"
    ).open("x", encoding="utf8") as journal:
        engine = Recorder(client, journal)

        def choose(prompt: Prompt, codes: Menu) -> Row:
            engine(prompt, codes)
            return engine.calls[-1]

        bundle = sample(model, memory, choose)
    summary = replay(bundle, memory)
    with (folder / f"{model}.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(canonical({**bundle, "summary": summary}) + "\n")
    return summary


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--memory", type=Path, required=True)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--out", type=Path, default=Path("data/value-models"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--models", choices=["qwen", "gemma", "both"])
    args = cli.parse_args()
    memory = json.loads(args.memory.read_bytes())
    check(memory["summary"] == verify(public(), memory), "Memory replay mismatch")
    check(memory["embedding"] == archived("qwen")["meta"]["model_sha256"], "Embedding mismatch")
    if args.replay:
        print(canonical(replay(json.loads(args.replay.read_bytes()), memory)))
        return
    for name in (ARCHIVES if args.models == "both" else [args.models]):
        report = run(name, memory, args.runtime, args.out)
        print(name, {key: report[key]["correct"] for key in "ACSEPMLK"}, flush=True)


if __name__ == "__main__":
    main()
