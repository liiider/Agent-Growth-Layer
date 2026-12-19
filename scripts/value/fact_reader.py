"""A limited input repair and an independent source check for historical evidence."""

import re
from datetime import date

from benchmark.protocol import check
from scripts.value import compare_passages as cp
from scripts.value import step_teacher
from scripts.value.decisions import Row

MONTHS = ("January February March April May June July August September October November "
          "December").split()
NUMBER = {word.lower(): i for i, month in enumerate(MONTHS, 1) for word in (month, month[:3])}
JOINED = re.compile(r"(?<!\d)(?:1\d{3}|20\d{2})\d{1,2}(?!\d)")
PAIR = re.compile(
    r"\b(\d\d?)\s+([a-zA-Z]+)\s+((?:1\d{3}|20\d{2}))(\d\d?)\s+"
    r"([a-zA-Z]+)\s+((?:1\d{3}|20\d{2}))\b"
)
MODES = ("skip", "repair")


def split_dates(text: str) -> dict[str, int]:
    matches = list(PAIR.finditer(text))
    if len(matches) != 1:
        return {}
    match, = matches
    if cp.YEAR.search(text[:match.start()]) or cp.YEAR.search(text[match.end():]):
        return {}
    day, month, start, day2, month2, end = match.groups()
    try:
        first = date(int(start), NUMBER[month.lower()], int(day))
        second = date(int(end), NUMBER[month2.lower()], int(day2))
    except (KeyError, ValueError):
        return {}
    return {"start": first.year, "end": second.year, "span": second.year - first.year} \
        if first < second else {}


def years(text: str, mode: str) -> dict[str, int]:
    check(mode in MODES, "Unknown reader")
    suspect = [m[1] for m in re.finditer(r"\(([^()]{1,155})\)", text[:280])
               if m.start() <= 150 and JOINED.search(m[1])]
    if not suspect:
        return cp.years(text)
    if mode == "skip" or len(suspect) != 1:
        return {}
    return split_dates(suspect[0])


def _signs(a: dict[str, int], b: dict[str, int]) -> Row:
    return {k: "lt" if a[k] < b[k] else ("gt" if a[k] > b[k] else "eq") for k in a if k in b}


def confirm(
    options: tuple[str, str], role: str, signs: Row, facts: list[list[str]],
) -> Row:
    """No answer or proposed direction enters the independent fact check."""
    check(role in ("linked", "direct"), "Not a comparison role")
    targets = step_teacher._walk(facts, list(options), "director" if role == "linked" else "self")
    if not targets:
        return {}
    starts = {"date of birth", "inception", "publication date"}
    if any(len(obj.keys() & starts) > 1 for obj in targets):
        return {}
    a, b = (step_teacher._numbers(v) for v in targets)
    return {k: v for k, v in _signs(a, b).items() if k in signs}


def alternatives(question: str, docs: list[str]) -> Row:
    original = cp.extract(question, docs)
    if not original:
        return {}
    titles = [s.partition("\n")[0].strip() for s in docs]
    bodies = [s.partition("\n")[2].strip() for s in docs]
    match = cp._match(cp.words(question), titles)
    assert match
    rest, i, _, j, _ = match
    key = tuple(w for w in rest if w not in cp.FILLER)
    if original.role == "linked":
        a = cp._linked(i, titles, bodies)
        b = cp._linked(j, titles, bodies)
        if a is None or b is None or a == b or {i, j}.intersection((a, b)):
            return {k: {"signs": {}, "expert": None} for k in MODES}
        i, j = a, b
    out = {}
    for mode in MODES:
        signs = _signs(years(bodies[i], mode), years(bodies[j], mode))
        out[mode] = {"signs": signs, "expert": cp._expert(key, signs)}
    return out
