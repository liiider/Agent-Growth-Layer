"""Compare ordinary use of the same verified work with a reusable comparison policy."""

from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import daily, work_study
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.models import Prompt
from scripts.value.procedures import FIELDS, SIDES
from scripts.value.team import elapsed

PROTOCOL = "positive-1"
LABELS = (*SIDES, "neither")
CODES: dict[str, str] = dict(zip("ABC", LABELS, strict=True))
SHORTCUTS = "TLNGJA"
SYSTEM = (
    "Choose between A and B to answer a comparison question. The supplied comparisons "
    "are for the required objects (directly or via their respective directors). "
    "START is the first year, END the final year, and SPAN the duration. "
    "Use the question to determine which field and direction matter. "
    "Verified examples, if present, show vote counts on the same task for other objects. "
    "Return only A or B. If the required comparison is missing or equal, return C."
)


def history(held: int, cases: list[Row], labels: dict[str, str]) -> Row:
    _, folds, _, _ = crossfit(held)
    prior = [r for r in cases if r["fold"] in folds]
    check(labels.keys() == {r["id"] for r in prior} and set(labels.values()) <= set(LABELS)
          and len(labels) == len(prior), "Only independent completed records allowed")
    grouped: Row = {}
    for item in prior:
        scope = grouped.setdefault(item["workflow"], {})
        token = hash_value(item["signs"])
        key = scope.setdefault(token, {"signs": item["signs"], "counts": dict.fromkeys(LABELS, 0)})
        key["counts"][labels[item["id"]]] += 1
    return grouped


def relation(signs: dict[str, str]) -> str:
    fields = {"start": "开始时间", "end": "结束时间", "span": "持续时长"}
    compare = {"lt": "左边小", "gt": "右边小", "eq": "相同"}
    return "，".join(fields[k] + compare[signs[k]] for k in FIELDS if k in signs)


def _english(signs: dict[str, str]) -> str:
    order = {"lt": "A<B", "gt": "A>B", "eq": "A=B"}
    return ", ".join(f"{k.upper()} {order[signs[k]]}" for k in FIELDS if k in signs)


def prompt(q: Row, question: str, options: list[str], records: list[Row]) -> Prompt:
    lines = [question, f"A = {options[0]}", f"B = {options[1]}"]
    if records:
        lines.append("Verified examples")
        for rec in records:
            votes = " ".join(f"{code}={rec['counts'][value]}" for code, value in CODES.items())
            lines.append(f"{_english(rec['signs'])} -> {votes}")
    lines.append("Current pair: " + _english(q["signs"]))
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(lines)}]


def _direct(data: Row, hits: list[str], target: Row) -> str | None:
    for key in hits:
        row = data[key]
        if row["signs"] == target:
            seen = [k for k, n in row["counts"].items() if n]
            if len(seen) == 1 and seen[0] in SIDES:
                return seen[0]
    return None


def interpret(q: Row, records: Row, hits: list[str]) -> tuple[Row, Row]:
    check(set(hits) <= records.keys() and len(set(hits)) == len(hits) == min(3, len(records)),
          "Unrecognized Mem0 response")
    values, times = {}, {}
    ts = perf_counter_ns()
    values["T"] = _direct(records, hits, q["signs"])
    times["T"] = elapsed(ts)
    ts = perf_counter_ns()
    past: list[Row] = [
        {"signs": r["signs"], "winner": k, "role": "shared"}
        for r in records.values() for k, n in r["counts"].items() for _ in range(n)
    ]
    setup = elapsed(ts)
    ts = perf_counter_ns()
    values["G"] = daily.choices(past, q)["work"]
    times["G"] = setup + elapsed(ts)
    for k, mode in (("L", "mirror"), ("N", "nearest")):
        ts = perf_counter_ns()
        old = [(r["signs"], r["winner"]) for r in past]
        values[k] = work_study.lookup(old, q["signs"], mode)
        times[k] = setup + elapsed(ts)
    values["J"] = values["L"] or values["G"]
    times["J"] = times["L"] + (0 if values["L"] else times["G"])
    values["A"] = q["expert"]
    times["A"] = 0  # already included in shared field extraction
    return values, times


def order(key: str) -> list[str]:
    return sorted("FM", key=lambda name: hash_value([PROTOCOL, key, name]))
