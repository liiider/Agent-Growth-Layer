"""Translate verified historical tool calls into two steps. Never run on recipient labels."""

from scripts.value.answer_scoring import tokenize
from scripts.value.compare_passages import YEAR
from scripts.value.step_reader import LINKS, OUTPUTS, Query


def _key(value: str) -> tuple[str, ...]:
    return tokenize(value.partition("(")[0])


def _walk(
    records: list[list[str]], roots: list[str], via: str,
) -> list[dict[str, str]] | None:
    objects = []
    for root in roots:
        source = root
        if via != "self":
            destinations = {v for a, rel, v in records if _key(a) == _key(root) and rel == via}
            if len(destinations) != 1:
                return None
            source = destinations.pop()
        pairs = [(k, v) for a, k, v in records if _key(a) == _key(source)]
        if not pairs or len(dict(pairs)) != len(pairs):
            return None
        objects.append(dict(pairs))
    return objects


def _numbers(obj: dict[str, str]) -> dict[str, int]:
    dates = {}
    for k, value in obj.items():
        years = YEAR.findall(value)
        if len(years) != 1:
            continue
        if k in {"date of birth", "inception", "publication date"}:
            dates["start"] = int(years[0])
        if k == "date of death":
            dates["end"] = int(years[0])
    if dates.keys() == {"start", "end"} and dates["end"] >= dates["start"]:
        dates["span"] = dates["end"] - dates["start"]
    return dates


def _judgment(q: Query, objects: list[dict[str, str]], answer: str) -> str | None:
    if len(objects) == 1:
        terms = {OUTPUTS[k] for k, v in objects[0].items()
                 if k in OUTPUTS and tokenize(v) == tokenize(answer)}
        return terms.pop() if len(terms) == 1 else None
    if answer.lower() in {"yes", "no"}:
        key = "country of citizenship"
        if all(key in row for row in objects):
            same = tokenize(objects[0][key]) == tokenize(objects[1][key])
            if same == (answer.lower() == "yes"):
                return "same_citizenship"
        return None
    matches = [i for i, option in enumerate(q.options) if _key(option) == _key(answer)]
    if len(matches) != 1:
        return None
    left, right = [_numbers(obj) for obj in objects]
    fields = left.keys() & right.keys()
    if not fields:
        return None
    field = "span" if "span" in fields else min(fields)
    if left[field] == right[field]:
        return None
    smaller = int(left[field] > right[field])
    return ("min_" if smaller == matches[0] else "max_") + field


def teach(q: Query, records: list[list[str]], answer: str) -> str | None:
    options = set()
    for via in ("self", *LINKS):
        objects = _walk(records, list(q.options), via)
        if objects and (result := _judgment(q, objects, answer)):
            options.add(via + "." + result)
    return options.pop() if len(options) == 1 else None
