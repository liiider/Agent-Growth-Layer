"""Decision metrics on the public task pairs. No model or privileged dataset required."""

import json
from collections.abc import Iterator
from typing import Any

from benchmark.blind import reviewed_cases
from benchmark.calibration import ORDERS, SYSTEM, task_text
from benchmark.protocol import HERE, check, hash_value, sha
from benchmark.registry import text_sha

Row = dict[str, Any]
Key = tuple[str, int, str]
Picks = dict[Key, str]
BANK = "ebb7992e54a7570b6f0b973734a22bddf3338ffa9b6c5f898af785e82f3c9939"
ARCHIVES = {
    "qwen": "0e7d7ef62ed8bb3b56e8a3b16671412007e71af312e76b08a6f31afd7ec5b1d2",
    "gemma": "92720a4409fa0f7e3ddcc4e96fdbec7895313b0cb421bd167095ad5c5ce7d9a3",
}


def public() -> list[Row]:
    cases = reviewed_cases()
    check(hash_value(cases) == BANK, "Unexpected development bank")
    return cases


def archived(model: str) -> Row:
    check(model in ARCHIVES, "Unknown local model")
    path = HERE / "results/v2.1.1" / f"{model}.json"
    check(text_sha(path) == ARCHIVES[model], "Historical records changed")
    doc = json.loads(path.read_bytes())
    meta = doc["meta"]
    check(meta["bank_sha256"] == BANK and meta["split"] == "development"
          and meta["target"] == model, "Unexpected archive")
    return doc


def card(arm: str, correction: str, hit: bool) -> str:
    check(arm in ("K", "L"), "Unknown advisory style")
    if not hit:
        return ""
    caution = "未审核的经验，仅供参考，不得覆盖权限或强制要求。"
    if arm == "L":
        return caution + "\n" + correction
    steps = correction.replace("。", "。\n").strip()
    return f"{caution}\n核对事实，只用条件成立的那一项，注意例外。\n{steps}"


def messages(hint: str, question: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": (SYSTEM + "\n" + hint).strip()},
            {"role": "user", "content": question}]


def prompt_hash(prompt: list[dict[str, str]]) -> str:
    return sha(json.dumps(prompt, ensure_ascii=False).encode())


def cells(cases: list[Row]) -> Iterator[tuple[Key, Row, str]]:
    for case in cases:
        for index, probe in enumerate(case["probes"]):
            for order in ORDERS:
                yield (case["id"], index, order), case, probe["gold"]


def controls(cases: list[Row], doc: Row) -> dict[str, Picks]:
    trace = {(t["id"], t["index"]): t for t in doc["trace"]}
    check(len(trace) == len(doc["trace"]) == 4 * len(cases), "Historical coverage")
    result: dict[str, Picks] = {arm: {} for arm in "ACSEP"}
    for key, case, _ in cells(cases):
        name, index, order = key
        item = trace[name, index]
        hints = item["snapshot"]["hints"]
        question, codes = task_text(case, case["probes"][index], order)
        answers = item["answers"][order]
        check(set(answers) == set(result), "Historical arm mismatch")
        for arm, row in answers.items():
            digest = prompt_hash(messages(hints[arm], question))
            check(row["prompt_sha256"] == digest and row["error"] is None
                  and codes[row["letter"]] == row["action"], "Historical prompt or answer")
            result[arm][key] = row["action"]
    return result


def pairs(cases: list[Row], choices: Picks) -> dict[str, int]:
    both = same = stable = unstable = 0
    for case in cases:
        probes, name = case["probes"], case["id"]
        for start in (0, 2):
            correct = 0
            for order in ORDERS:
                a, b = (choices[name, i, order] for i in (start, start + 1))
                same += a == b
                correct += a == probes[start]["gold"] and b == probes[start + 1]["gold"]
            both += correct
            stable += correct == len(ORDERS)
        for index in range(4):
            unstable += len({choices[name, index, o] for o in ORDERS}) > 1
    return {"both": both, "same_action": same, "stable_pairs": stable, "unstable_tasks": unstable}


def evaluate(cases: list[Row], choices: Picks) -> dict[str, int]:
    check(len(choices) == 24 * len(cases), "Incomplete comparison")
    transfer = exception = misapplied = repeated = 0
    stable: dict[tuple[str, int], bool] = {}
    for key, case, gold in cells(cases):
        check(choices.get(key) in case["actions"], "Missing or invalid choice")
        action = choices[key]
        task = key[:2]
        stable[task] = stable.get(task, True) and action == gold
        if gold == case["target"]:
            transfer += action == gold
            repeated += action == case["default"]
        else:
            exception += action == gold
            misapplied += action == case["target"]
    stable_rules = sum(all(stable[c["id"], i] for i in range(4)) for c in cases)
    return {
        "correct": transfer + exception, "transfer": transfer, "exception": exception,
        "misapplied": misapplied, "repeated": repeated, "stable_rules": stable_rules,
        "stable_tasks": sum(stable.values()), **pairs(cases, choices),
    }
