"""Give the identical three approved examples to each memory and execution strategy."""

from collections.abc import Iterator
from dataclasses import dataclass

from agent_growth.comparison_review import schedule_comparisons

from benchmark.protocol import check, hash_value
from scripts.value import probe_study, probes, service_book
from scripts.value.decisions import Row
from scripts.value.models import Prompt
from scripts.value.procedures import FIELDS, SIDES, WORKERS
from scripts.value.schedule_replay import VERSION

History = list[tuple[dict[str, str], str]]
FLIP = {"lt": "gt", "gt": "lt", "eq": "eq"}
REVERSE = {"left": "right", "right": "left"}
CODES = {"A": "left", "B": "right", "C": "unknown"}
METHODS = ("exact", "mirror", "nearest", "field")
PROTOCOL = "shared-comparison-execution-1"


@dataclass(frozen=True)
class Question:
    key: str
    signs: dict[str, str]
    history: History
    field: str
    direction: str


def authorize(past: list[Row], grades: Row) -> tuple[Row, int]:
    probes._check(past)
    source = [{"workflow": r["workflow"], "revision": VERSION, "run_id": r["id"],
               "signs": r["signs"], "role": r["role"]} for r in past if "workflow" in r]
    plan = schedule_comparisons(source, limit=60)
    teaching = [q.answer(probe_study.winner(grades[q.run_id])) for q in plan.teaching]
    exams = plan.exams(source, teaching)
    answers = [q.answer(probe_study.winner(grades[q.run_id])) for q in exams]
    results = plan.assess(source, teaching, answers)
    active = {r.proposal.workflow: r for r in results if r.roles}
    index = {q["id"]: q for q in past}
    proofs = {k: v.proposal.model_dump(mode="json") for k, v in active.items()}
    history = [{**index[r.run_id], "winner": r.winner,
                "worker": WORKERS[int(hash_value(r.run_id)[:4], 16) % len(WORKERS)]}
               for r in teaching]
    checks = [index[q.run_id] for q in exams]
    marks = {q.run_id: grades[q.run_id] for q in exams}
    rules = service_book.design(proofs, history, checks, marks)
    check({k: tuple(r["roles"]) for k, r in rules.items()}
          == {k: v.roles for k, v in active.items()}, "Changed exam outcome")
    return rules, len(answers) + len(teaching)


def questions(past: list[Row], tasks: list[Row], rules: Row) -> list[Question]:
    probes._check(past + tasks)
    index = {q["id"]: q for q in past}
    result = []
    for task in tasks:
        rule = rules.get(task.get("workflow", ""))
        if not rule or task["role"] not in rule["roles"]:
            continue
        history = []
        for q in rule["evidence"]:
            row = index[q["source"]]
            check(row["workflow"] == task["workflow"] and row["signs"][rule["field"]] == q["sign"],
                  "Changed teaching case")
            history.append((row["signs"], rule["table"][q["sign"]]))
        check(len(history) == 3 and {s for _, s in history} == set(SIDES), "Incomplete history")
        direction = "min" if rule["table"]["lt"] == "left" else "max"
        result.append(Question(task["id"], task["signs"], history, rule["field"], direction))
    return result


def flip(signs: dict[str, str]) -> dict[str, str]:
    return {k: FLIP[v] for k, v in signs.items()}


def _one_field(history: History, target: dict[str, str]) -> str | None:
    possible = []
    for field, favoured in probes.OPS:
        if all(values.get(field) in ("lt", "gt") and (values[field] == favoured) == (w == "left")
               for values, w in history):
            possible.append((field, favoured))
    if len(possible) != 1 or {w for _, w in history} != set(SIDES):
        return None
    field, sign = possible[0]
    if target.get(field) not in ("lt", "gt"):
        return None
    return "left" if sign == target[field] else "right"


def lookup(history: History, target: dict[str, str], method: str) -> str | None:
    check(method in METHODS, "Invalid method")
    if method == "field":
        return _one_field(history, target)
    examples = history.copy()
    if method != "exact":
        examples.extend((flip(s), REVERSE[w]) for s, w in history)
    if method == "nearest":
        ranked = [(sum(signs.get(k) == v for k, v in target.items()), w) for signs, w in examples]
        best = max(score for score, _ in ranked)
        selected = {w for score, w in ranked if best and score == best}
    else:
        selected = {w for signs, w in examples if signs == target}
    return selected.pop() if len(selected) == 1 else None


def _features(signs: dict[str, str]) -> str:
    tokens = {"lt": "left<right", "gt": "left>right", "eq": "equal"}
    return ", ".join(name.upper() + "=" + (tokens[signs[name]] if name in signs else "missing")
                     for name in FIELDS)


def prompt(item: Question, arm: str, reverse: bool) -> Prompt:
    check(arm in ("F", "R"), "Unknown prompt")
    instruction = (
        "Apply one policy to a new pair. Exactly one field determines the choice, "
        "always taking the smaller value or always the larger value. "
        "If the required field is equal or missing, defer. "
        "Return just one letter. A = select left. B = select right. C = defer."
    )
    if arm == "F":
        lines = ["Infer the policy from these verified examples."]
        lines.extend(f"{_features(s)} -> select {winner}" for s, winner in item.history)
    else:
        direction = "smaller" if item.direction == "min" else "larger"
        lines = [f"Select the option with the {direction} {item.field.upper()} value."]
    lines.append("New pair: " + _features(flip(item.signs) if reverse else item.signs))
    return [{"role": "system", "content": instruction},
            {"role": "user", "content": "\n".join(lines)}]


def requests(items: list[Question]) -> Iterator[tuple[str, str, bool, Prompt]]:
    for item in items:
        order = [(k, v) for k in ("F", "R") for v in (False, True)]
        for arm, reverse in sorted(order, key=lambda p: hash_value([PROTOCOL, item.key, p])):
            yield item.key, arm, reverse, prompt(item, arm, reverse)
