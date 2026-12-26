"""Predict one decision from an approved pair without access to the recipient's label."""

from collections.abc import Mapping
from dataclasses import dataclass

from benchmark.calibration import ORDERS
from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row, messages
from scripts.value.models import Menu, Prompt
from scripts.value.routing import Vector, clauses, cosine

GUARDED = "RBTH"
METHODS = "NPX" + GUARDED
DEFER = "证据不足、矛盾或无关，交给负责人核实"
Vectors = Mapping[str, Vector]


@dataclass(frozen=True)
class Handoff:
    correction: str
    examples: tuple[tuple[str, str], ...]
    conditions: Menu
    menu: Menu


def handoff(case: Row, start: int, vectors: Vectors) -> Handoff:
    check(start in (0, 2), "Unexpected historical background")
    menu = dict(case["far_actions" if start == 0 else "actions"])
    taught = [(p["task"], p["gold"]) for p in case["probes"][start:start + 2]]
    examples = tuple(sorted(taught, key=lambda pair: hash_value(pair[0])))
    actions = [v for _, v in examples]
    check(len(set(menu.values())) == len(menu) == 3 and "defer" not in menu
          and len(set(actions)) == len(examples) == len({k for k, _ in examples}) == 2
          and set(actions) <= set(menu), "Need two distinct historical choices")
    pieces = clauses(case["correction"])
    check(len(set(pieces)) == len(pieces) == 2, "Expected two original clauses")

    def assign(order: list[str]) -> float:
        return sum(cosine(vectors[item], vectors[menu[code]])
                   for item, code in zip(pieces, order, strict=True))

    normal, swapped = assign(actions), assign(actions[::-1])
    pairs = zip(actions if normal > swapped else actions[::-1], pieces, strict=True)
    return Handoff(case["correction"], examples, dict(pairs) if normal != swapped else {}, menu)


def quick(info: Handoff, task: str, vectors: Vectors) -> Menu:
    check(len(info.examples) == 2, "Missing historical decision")
    query = vectors[task]
    left, right = (a for _, a in info.examples)
    samples = {a: cosine(query, vectors[text]) for text, a in info.examples}
    rules = {a: cosine(query, vectors[text]) for a, text in info.conditions.items()}

    def prefer(scores: dict[str, float]) -> str:
        if not scores or scores[left] == scores[right]:
            return "defer"
        return left if scores[left] > scores[right] else right

    best = prefer(samples)
    return {"example": best, "clause": prefer(rules),
            "average": prefer({k: samples[k] + v for k, v in rules.items()}),
            "mismatch": {left: right, right: left, "defer": "defer"}[best]}


def _prior(info: Handoff, task: str, arm: str, vectors: Vectors) -> str:
    items = info.examples
    if arm == "N":
        nearest = quick(info, task, vectors)["example"]
        items = tuple(r for r in items if r[1] == nearest)
    actions = [a for _, a in items]
    if arm == "X":
        actions.reverse()
    return "\n".join(
        f"已核实案例「{text}」采取「{info.menu[a]}」。"
        for (text, _), a in zip(items, actions, strict=True)
    )


def prompt(info: Handoff, task: str, order: str, arm: str, vectors: Vectors) -> tuple[Prompt, Menu]:
    check(order in ORDERS and arm in tuple(METHODS), "Unknown order or treatment")
    texts = dict(info.menu)
    if arm in GUARDED:
        texts = {a: info.menu[a] for _, a in info.examples}
        if arm == "T":
            texts = {a: text for text, a in info.examples}
        if arm == "H":
            check(bool(info.conditions), "Unresolved action alignment")
            texts = {a: f"{info.conditions[a]}。已核实案例「{text}」" for text, a in info.examples}
        texts["defer"] = DEFER
    keys = sorted(texts)
    mapping = {c: keys[int(i)] for c, i in zip("ABC", order, strict=True)}
    options = [c + ". " + texts[key] for c, key in mapping.items()]
    question = "\n".join([task, *options])
    hint = "" if arm in ("H", "T") else info.correction
    if arm in ("N", "P", "X", "B"):
        hint += "\n" + _prior(info, task, arm, vectors)
    if arm not in GUARDED:
        return messages(hint, question), mapping
    goal = "选择本次应采取的处理方式。" if arm in ("R", "B") else "选择与本次判定条件相符的一项。"
    system = (goal + "只看本次提供的事实。缺证、无关或矛盾时交给负责人核实。"
              "只回答一个选项字母。\n" + hint).strip()
    return [{"role": "system", "content": system}, {"role": "user", "content": question}], mapping
