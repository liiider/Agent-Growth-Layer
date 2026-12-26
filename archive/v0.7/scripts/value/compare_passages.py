"""A deliberately limited host adapter for English comparisons in the existing excerpts."""

import re
import unicodedata
from dataclasses import dataclass

from benchmark.protocol import hash_value

YEAR = re.compile(r"\b(?:1\d{3}|20\d{2})\b")
FILLER = set(
    "was were is has have which film the who of than other whose director album university".split()
)
LINK = re.compile(r"\bdirected by\s+", re.I)
Words = tuple[str, ...]


def words(text: str) -> Words:
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def years(text: str) -> dict[str, int]:
    """Leading biographical dates or a product year. Reject narrative dates in a clipped body."""
    intro = text[:280]
    for m in re.finditer(r"\(([^()]{1,155})\)", intro):
        dates = m[1]
        values = list(YEAR.finditer(dates))
        if m.start() > 150 or not values:
            continue
        if len(values) == 2:
            bridge = dates[values[0].end():values[1].start()]
            if not re.search(r"[-–—−]", bridge):
                return {}
            start, end = (int(v[0]) for v in values)
            return {"start": start, "end": end, "span": end - start} if start <= end else {}
        if len(values) == 1 and re.search(r"\bborn\b", dates[:values[0].start()], re.I):
            return {"start": int(values[0][0])}
    match = re.search(
        r"\b(?:is|was|released|established|founded)\b[^.!?()\d]{0,34}((?:1\d{3}|20\d{2}))\b",
        intro[:150], re.I,
    )
    return {"start": int(match[1])} if match else {}


@dataclass(frozen=True)
class Pair:
    workflow: str
    role: str
    options: tuple[str, str]
    signs: dict[str, str]
    expert: str | None


def _names(titles: list[str]) -> list[tuple[Words, int, str]]:
    return [(words(variant), i, variant) for i, name in enumerate(titles)
            for variant in dict.fromkeys((name, name.partition("(")[0].strip()))
            if words(variant)]


def _match(tokens: Words, titles: list[str]) -> tuple[Words, int, str, int, str] | None:
    names = _names(titles)
    hits = []
    for k, token in enumerate(tokens):
        if token != "or":
            continue
        for first, i, a in names:
            if k < len(first) or tokens[k - len(first):k] != first:
                continue
            for second, j, b in names:
                if i == j or tokens[k + 1:k + 1 + len(second)] != second:
                    continue
                rest = tokens[:k - len(first)] + tokens[k + 1 + len(second):]
                hits.append((rest, i, a, j, b))
    if not hits:
        return None
    longest = min(len(hit[0]) for hit in hits)
    choices = [hit for hit in hits if len(hit[0]) == longest]
    return choices[0] if len(choices) == 1 else None


def _linked(i: int, titles: list[str], bodies: list[str]) -> int | None:
    targets = set()
    for m in LINK.finditer(bodies[i]):
        remaining = words(bodies[i][m.end():])
        for name, j, _ in _names(titles):
            if i != j and remaining[:len(name)] == name:
                targets.add(j)
    return targets.pop() if len(targets) == 1 else None


def _signals(i: int, j: int, linked: bool, titles: list[str],
             bodies: list[str]) -> dict[str, str]:
    if linked:
        a, b = _linked(i, titles, bodies), _linked(j, titles, bodies)
        if a is None or b is None or a == b or {i, j}.intersection((a, b)):
            return {}
        i, j = a, b
    left, right = years(bodies[i]), years(bodies[j])
    return {k: "lt" if left[k] < right[k] else ("eq" if left[k] == right[k] else "gt")
            for k in sorted(left.keys() & right.keys())}


def _expert(key: Words, signs: dict[str, str]) -> str | None:
    # This manually specified baseline never supplies labels or the learned operation.
    terms = set(key)
    low = bool(terms & {"first", "earlier", "older"})
    high = bool(terms & {"later", "younger", "recently", "longer"})
    if low == high:
        return None
    field = "span" if "longer" in terms else ("end" if "died" in terms else "start")
    relation = signs.get(field)
    if not relation or relation == "eq":
        return None
    return "left" if (relation == "lt") == low else "right"


def extract(question: str, passages: list[str]) -> Pair | None:
    titles = [text.partition("\n")[0].strip() for text in passages]
    bodies = [text.partition("\n")[2].strip() for text in passages]
    match = _match(words(question), titles)
    if match is None:
        return None
    rest, i, a, j, b = match
    key = tuple(w for w in rest if w not in FILLER)
    if not key or words(a) == words(b):
        return None
    linked = "director" in rest
    signs = _signals(i, j, linked, titles, bodies)
    return Pair(hash_value(key), "linked" if linked else "direct", (a, b), signs,
                _expert(key, signs))
