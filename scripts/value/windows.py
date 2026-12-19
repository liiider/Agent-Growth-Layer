"""Minimal handover. Only the writer sees completed cases and only the reader sees new ones."""

from benchmark.protocol import check, hash_value
from scripts.value import compare_passages, positive, projection
from scripts.value.decisions import Row
from scripts.value.models import Prompt
from scripts.value.votes import FIELD

STUDY = "new-window-1"
ARMS = "FMHGZJD"
TARGET = {"id", "workflow", "question", "options", "signs"}
PRIOR = {"id", "workflow", "signs", "winner", "fold"}
DIRECTIONS = {"left": "smaller", "right": "larger"}


def teach(held: int, source: list[Row]) -> tuple[Row, Row]:
    check(all(r.keys() == PRIOR for r in source), "Only historical relationships permitted")
    labels = {r["id"]: r["winner"] for r in source}
    check(len(labels) == len(source), "Duplicate receipt")
    ledger = positive.history(held, source, labels)
    guides = {}
    names = {field: name for name, field in FIELD.items()}
    for scope, entries in ledger.items():
        records = [
            {"workflow": scope, "winner": label,
             "signs": {FIELD[k]: v for k, v in r["signs"].items()}}
            for r in entries.values() for label, n in r["counts"].items() for _ in range(n)
        ]
        rule = projection.plan(records, scope)
        if rule.field and rule.low:
            guides[scope] = [names[rule.field], DIRECTIONS[rule.low]]
    return ledger, guides


def manual(task: Row) -> list[str] | None:
    terms = compare_passages.words(task["question"])
    match = compare_passages._match(terms, task["options"])
    if not match:
        raise ValueError("Missing current comparison")
    parts = tuple(v for v in match[0] if v not in compare_passages.FILLER)
    check(hash_value(parts) == task["workflow"], "Current wording mismatch")
    # A synthetic less-than relation reveals what the original parser prescribes.
    # Never pass this task's signs or a previous outcome into this intervention.
    for field in FIELD:
        side = compare_passages._expert(parts, {field: "lt"})
        if side:
            return [field, DIRECTIONS[side]]
    return None


def messages(task: Row, arm: str, saved: Row, lookup: Row) -> Prompt:
    check(task.keys() == TARGET and len(task["options"]) == 2
          and len(arm) == 1 and arm in ARMS, "Unexpected current input")
    key = task["workflow"]
    if arm not in "MJ":
        check(not lookup, "Unexpected query history")
    if arm in "FHZ":
        check(not saved, "Current-only comparison cannot use historical data")
    question = task["question"] if arm in "FMHG" else "Workflow " + key[:12]
    records = []
    if arm in "MJ":
        store = saved.get(key, {})
        found = lookup[task["id"]]
        check(len(set(found)) == len(found) == min(3, len(store)) and set(found) <= store.keys(),
              "Unexpected retrieval")
        records = [store[i] for i in found]
    prompt = positive.prompt(task, question, task["options"], records)
    guide = manual(task) if arm == "H" else saved.get(key) if arm in "GD" else None
    if guide:
        check(isinstance(guide, list) and len(guide) == 2 and guide[0] in FIELD
              and guide[1] in DIRECTIONS.values(), "Invalid guidance")
        note = f"Comparison rule: Choose the item with the {guide[1]} {guide[0].upper()}."
        prompt[1]["content"] += "\n" + note
    return prompt
