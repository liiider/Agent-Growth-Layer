"""A text-only diagnostic for finite action sets. No task IDs, labels or domain logic."""

import math
import re
from collections.abc import Mapping, Sequence
from itertools import permutations

Vector = tuple[float, ...]


def unit(values: Sequence[float]) -> Vector:
    if not values or not all(type(v) in {int, float} and math.isfinite(v) for v in values):
        raise ValueError("Embedding has invalid coordinates.")
    length = math.hypot(*values)
    if not length or not math.isfinite(length):
        raise ValueError("Invalid embedding norm.")
    return tuple(v / length for v in values)


def cosine(a: Vector, b: Vector) -> float:
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def clauses(text: str) -> tuple[str, ...]:
    items = tuple(s.strip() for s in re.split("[。；;]", text) if s.strip())
    if len(items) != 1:
        return items
    value = items[0]
    boundaries = [i for i, c in enumerate(value) if c in "，," and 0 < i < len(value) - 1]
    if boundaries:
        mid = min(boundaries, key=lambda i: abs(len(value) - 2 * i - 1))
        return value[:mid].strip(), value[mid + 1:].strip()
    return items


def advise(
    task: str, actions: Sequence[str], correction: str | None, vectors: Mapping[str, Vector]
) -> dict[str, str | None]:
    if len(set(actions)) != 3 or len(actions) != 3 or not all(actions):
        raise ValueError("Expected three unique actions.")
    menu = sorted(actions)
    scores = {a: cosine(vectors[task], vectors[a]) for a in menu}
    raw = max(menu, key=scores.__getitem__)
    if not correction:
        return {"raw": raw, "whole": raw, "nearest": raw, "pair": raw, "confident": None}
    whole = max(menu, key=lambda a: scores[a] + cosine(vectors[correction], vectors[a]))
    parts = clauses(correction)
    if len(parts) != 2:
        return {"raw": raw, "whole": whole, "nearest": whole, "pair": whole, "confident": None}
    relevance = [cosine(vectors[task], vectors[p]) for p in parts]
    selected = int(relevance[1] > relevance[0])
    aligned = [{a: cosine(vectors[part], vectors[a]) for a in menu} for part in parts]
    nearest = max(menu, key=aligned[selected].__getitem__)
    matches = [(aligned[0][a] + aligned[1][b], (a, b)) for a, b in permutations(menu, 2)]
    matches.sort(key=lambda item: -item[0])
    pair = matches[0][1][selected]
    decisive = min(abs(relevance[0] - relevance[1]), matches[0][0] - matches[1][0]) >= 0.03
    return {"raw": raw, "whole": whole, "nearest": nearest,
            "pair": pair, "confident": pair if decisive else None}
