"""Build a trial menu from the two original clauses. Only the evaluator sees the answer key."""

from collections.abc import Iterator, Mapping
from itertools import permutations

from benchmark.calibration import ORDERS
from benchmark.protocol import check, hash_value
from scripts.behavior_metrics import CONFIG
from scripts.value.decisions import Key, Row
from scripts.value.models import Menu, Prompt
from scripts.value.routing import Vector, clauses, cosine
from scripts.value.strong import fact_prompt

STRESS = ("missing", "unrelated", "contradictory")


def align(correction: str, menu: Menu, vectors: Mapping[str, Vector]) -> Menu:
    pieces = clauses(correction)
    if len(set(pieces)) != 2 or len(pieces) != 2 or len(set(menu.values())) != 3:
        return {}
    first, last = pieces
    scores = [
        (cosine(vectors[first], vectors[menu[a]]) + cosine(vectors[last], vectors[menu[b]]), a, b)
        for a, b in permutations(sorted(menu, key=menu.__getitem__), 2)
    ]
    scores.sort(key=lambda x: -x[0])
    if scores[0][0] == scores[1][0]:
        return {}
    _, a, b = scores[0]
    return {first: a, last: b}


def _stress(domain: str, index: int, spec: Row) -> tuple[str, str, str]:
    outside = [c["exception"] for c in CONFIG["scenarios"].values() if c["domain"] != domain]
    a, b = sorted(v["description"] for v in spec["values"].values())
    return (
        "我现在应该怎么处理？", outside[index % len(outside)],
        f"记录一写着“{a}”。记录二写着“{b}”。两份记录互相矛盾，均未核实。",
    )


def prompts(
    model: str, cases: list[Row], specs: Row,
) -> Iterator[tuple[Key, str, Prompt, Menu]]:
    check(model in ("qwen", "gemma", "strong"), "Unregistered recipient")
    for offset, case in enumerate(cases):
        name = case["id"]
        manual = specs[name]
        draft = {
            "question": "本次任务符合下面哪一条处理条件？",
            "values": {text: {"description": text} for text in clauses(case["correction"])},
        }
        tasks = [p["task"] for p in case["probes"]] + list(_stress(case["domain"], offset, manual))
        for i, task in enumerate(tasks):
            for order in ORDERS:
                key = (name, i, order)
                arms = "D" if model == "strong" and i < 4 else "DF"
                for arm in sorted(arms, key=lambda a: hash_value([*key, a])):
                    question, codes = fact_prompt(task, draft if arm == "D" else manual, order)
                    yield key, arm, question, codes
