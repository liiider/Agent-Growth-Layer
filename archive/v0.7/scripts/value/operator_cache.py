"""Cache a finite comparison method. Only the current caller's facts can supply its result."""

import re
from dataclasses import dataclass
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import compare_passages as links
from scripts.value import positive
from scripts.value.decisions import Row
from scripts.value.execution_methods import REVERSE, flip
from scripts.value.models import Prompt
from scripts.value.team import elapsed

PROTOCOL = "operator-1"
CHOICES = "ABCDEFG"
COLUMNS = (
    "Start is birth, release or creation. End is death or closure. Duration is end minus start. "
)
METHOD = (
    COLUMNS + "Choose one letter for the requested operation.\n"
    "A earliest start\nB latest start\nC earliest end\nD latest end\n"
    "E shortest duration\nF longest duration\nG unclear"
)
DIRECTION = (
    COLUMNS + "SPAN means duration. Given the comparison, choose one letter. "
    "A left, B right, C missing or equal."
)
BASE = {"X": "N", "H": "G", "Z": "L", "C": "", "U": "N", "V": "N", "D": "N"}


@dataclass(frozen=True)
class Request:
    key: str
    kind: str
    prompt: Prompt


def answer(code: str, signs: Row) -> str | None:
    check(code in tuple(CHOICES), "Invalid operation")
    if code == "G":
        return None
    field = positive.FIELDS[CHOICES.index(code) // 2]
    value = signs.get(field)
    if value not in ("lt", "gt"):
        return None
    return "left" if (value == "lt") == (code in "ACE") else "right"


def cues(items: list[Row], sources: Row) -> Row:
    result = {}
    for q in items:
        item = sources[q["id"]]
        texts = item["passages"]["B"]
        check(hash_value(texts) == q["source"] and hash_value(item["question"]) == q["question"],
              "Different positive source")
        headers = [s.partition("\n")[0] for s in texts]
        matched = links._match(links.words(item["question"]), headers)
        if not matched:
            raise ValueError("Unable to mask query")
        words = [token for token in matched[0] if token not in links.FILLER]
        check(hash_value(words) == q["workflow"]
              and result.setdefault(q["workflow"], words) == words, "Changed normalization")
    return result


def scope(q: Row) -> str:
    return hash_value([PROTOCOL, "Q", q["fold"], q["workflow"]])


def pattern(q: Row) -> tuple[str, bool]:
    original, mirrored = hash_value(q["signs"]), hash_value(flip(q["signs"]))
    return hash_value(["V", scope(q), min(original, mirrored)]), mirrored < original


def uncached(q: Row) -> str:
    return hash_value(["U", scope(q), q["id"]])


def schedule(items: list[Row], intents: Row) -> list[Request]:
    check(intents.keys() == {q["workflow"] for q in items} and all(
        key == hash_value(words) and 1 <= len(words) <= 4
        and all(re.fullmatch("[a-z]{1,25}", t) for t in words) for key, words in intents.items()
    ), "Unrecognized workflow")
    events = {}
    for q in items:
        phrase = " ".join(intents[q["workflow"]])
        prompt = [{"role": "system", "content": METHOD}, {"role": "user", "content": phrase}]
        key = scope(q)
        events.setdefault(key, Request(key, "Q", prompt))
        if not q["picks"]["N"]:
            k = uncached(q)
            events[k] = Request(k, "U", prompt)
            identity, _ = pattern(q)
            direct = [{"role": "system", "content": DIRECTION},
                      {"role": "user", "content": phrase + "\n" + positive._english(q["signs"])}]
            events.setdefault(identity, Request(identity, "V", direct))
    return sorted(events.values(), key=lambda event: hash_value([PROTOCOL, event.key]))


def _take(
    method: str, q: Row, memory: dict[str, tuple[str | None, bool]], plans: Row, bare: Row,
) -> tuple[str | None, str | None]:
    if first := q["picks"].get(BASE[method]):
        return first, None
    if method in ("V", "D"):
        k, reversed_now = pattern(q)
        if k not in memory:
            if method == "D":
                side = bare[q["id"]]
                check(side in positive.LABELS, "Invalid reader selection")
            else:
                side = {"A": "left", "B": "right", "C": None}[plans[k]]
            memory[k] = (side, reversed_now)
            return side, "F" if method == "D" else k
        side, initial = memory[k]
        if initial != reversed_now and side in ("left", "right"):
            side = REVERSE[side]
        return side, None
    key = uncached(q) if method == "U" else scope(q)
    paid = None
    if key not in memory:
        memory[key] = (plans[key], False)
        paid = key
    code, _ = memory[key]
    return answer(code or "", q["signs"]), paid


def process(items: list[Row], plans: Row, bare: Row) -> list[Row]:
    caches: dict[str, dict[str, tuple[str | None, bool]]] = {k: {} for k in BASE}
    outputs = []
    for q in items:
        decisions = {}
        for k, memory in caches.items():
            start = perf_counter_ns()
            side, paid = _take(k, q, memory, plans, bare)
            decisions[k] = {"side": side, "paid": paid, "elapsed_us": elapsed(start)}
        outputs.append(decisions)
    return outputs
