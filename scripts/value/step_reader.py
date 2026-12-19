"""Read a bounded set of typed fields from current excerpts, without question labels."""

import re
from dataclasses import dataclass
from itertools import product

from scripts.value.compare_passages import Words, words, years

NOISE = frozenset(
    "a an the who what when which whose is are was were has have do did does film of "
    "or and both two than other s he she in more to album".split()
)
LINKS = {
    "director": r"directed by",
    "composer": r"(?:composed by|music by)",
    "performer": r"(?:album|song|single) by",
    "father": r"(?:(?:son|daughter|child) of|father was)",
    "mother": r"(?:mother was|mother is)",
    "spouse": r"(?:married|wife of|husband of|spouse was)",
}
NOUNS = {**{k: k for k in LINKS}, "wife": "spouse", "husband": "spouse",
         "directors": "director", "paternal": "father", "maternal": "mother"}
OUTPUTS = {
    "place of birth": "birthplace", "place of death": "deathplace", "date of birth": "birthdate",
    "date of death": "deathdate", "country of citizenship": "citizenship",
    "father": "father", "mother": "mother", "spouse": "spouse",
}
DATE = (
    r"(?:\d\d? [A-Za-z]+,? \d{4}|[A-Za-z]+ \d\d?,? \d{4})"
)
NAME = r"[A-ZÀ-Þ][\w'’\-]+(?: (?:of |de |van |von )?[A-ZÀ-Þ][\w'’\-]+){0,3}"
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
FULL_DATE = re.compile(rf"\b(?:\d{{1,2}} {MONTH},? \d{{4}}|{MONTH} \d{{1,2}},? \d{{4}})\b")


@dataclass(frozen=True)
class Query:
    roots: tuple[int, ...]
    options: tuple[str, ...]
    nav: str
    goal: Words

    @property
    def role(self) -> str:
        return "direct" if self.nav == "self" else "linked"


def _titles(docs: list[str]) -> dict[Words, dict[int, str]]:
    result: dict[Words, dict[int, str]] = {}
    for i, doc in enumerate(docs):
        title = doc.partition("\n")[0].strip()
        for key in (title, title.partition("(")[0].strip()):
            if name := words(key):
                result.setdefault(name, {}).setdefault(i, key)
    return result


def _names(tokens: Words, docs: list[str]) -> list[tuple[int, int, int, str]]:
    hits = []
    for name, choices in _titles(docs).items():
        for i in range(len(tokens) - len(name) + 1):
            if tokens[i:i + len(name)] == name:
                hits.extend((i, i + len(name), j, t) for j, t in choices.items())
    return [h for h in hits if not any(
        i <= h[0] and j >= h[1] and (i, j) != h[:2] for i, j, _, _ in hits
    )]


def anchor(question: str, docs: list[str]) -> Query | None:
    """Require a unique mentioned title or a unique pair joined by or/and."""
    tokens = words(question)
    hits = _names(tokens, docs)
    pairs = [(a, b) for a, b in product(hits, repeat=2)
             if b[0] == a[1] + 1 and tokens[a[1]] in ("or", "and") and a[2] != b[2]]
    if len(pairs) == 1:
        used = list(pairs[0])
    elif len(hits) == 1 and "or" not in tokens:
        used = hits
    else:
        return None
    rest = tokens[:used[0][0]] + tokens[used[-1][1]:]
    cues = [w for w in rest if w in NOUNS]
    # In "father of the director of X" start with director. X's father is the reverse.
    first = (cues[-1] if used[0][0] > len(tokens) // 2 else cues[0]) if cues else "self"
    goal = tuple(w for w in rest if w not in NOISE and w != first)
    if not goal:
        return None
    return Query(tuple(h[2] for h in used), tuple(h[3] for h in used), first, goal)


def _target(i: int, via: str, docs: list[str]) -> int | None:
    if via == "self":
        return i
    start = docs[i].partition("\n")[2]
    titles = _titles(docs)
    targets = set()
    for m in re.finditer(rf"\b{LINKS[via]}\s+", start, re.I):
        tail = words(start[m.end():])
        matches = [name for name in titles if tail[:len(name)] == name]
        if matches:
            targets.update(titles[max(matches, key=len)])
    return targets.pop() if len(targets) == 1 and i not in targets else None


def _one(pattern: str, text: str) -> str | None:
    values = set(re.findall(pattern, text))
    return values.pop() if len(values) == 1 else None


def _person(text: str) -> dict[str, str]:
    fields = {}
    lead = text[:480]
    if nationality := _one(r"\b(?:is|was) an? ([A-ZÀ-Þ][a-zà-ÿ]+(?:-[A-Z][a-z]+)?)\b", lead):
        fields["citizenship"] = nationality
    for name, op in (("birth", "[Bb]orn"), ("death", "[Dd]ied")):
        place = _one(rf"\b{op}(?: on)?(?: {DATE})? (?:in|at) ({NAME})", lead)
        if place:
            fields[name + "place"] = place
    timeline = years(lead)
    dates = FULL_DATE.findall(lead[:280])
    for edge, tag in (("start", "birthdate"), ("end", "deathdate")):
        if edge in timeline:
            choices = {v for v in dates if str(timeline[edge]) in v}
            if len(choices) == 1:
                fields[tag] = choices.pop()
    for k in ("father", "mother", "spouse"):
        if match := _one(rf"\b{LINKS[k]}\s+({NAME})", lead):
            fields[k] = match
    return fields


def _compare(q: Query, left: str, right: str) -> dict[str, str]:
    values = {}
    a, b = years(left), years(right)
    for field in a.keys() & b.keys():
        if a[field] == b[field]:
            continue
        idx = int(a[field] > b[field])
        values["min_" + field] = q.options[idx]
        values["max_" + field] = q.options[1 - idx]
    x, y = (_person(t).get("citizenship") for t in (left, right))
    if x and y:
        values["same_citizenship"] = "yes" if x == y else "no"
    return values


def outcomes(q: Query, docs: list[str]) -> dict[str, str]:
    """Enumerate what the same tools could return to any policy on these authorized excerpts."""
    result = {}
    for via in ("self", *LINKS):
        ids = [_target(i, via, docs) for i in q.roots]
        if None in ids or len(set(ids)) != len(ids):
            continue
        bodies = [docs[i].partition("\n")[2] for i in ids if i is not None]
        fields = _person(bodies[0]) if len(ids) == 1 else _compare(q, *bodies)
        result.update({via + "." + key: text for key, text in fields.items()})
    # Stable order even across different process hash seeds.
    return dict(sorted(result.items()))


def expert(q: Query) -> str | None:
    """Human-written analogue. No choices from this function teach the program."""
    via = NOUNS.get(q.nav, "self")
    tokens = set(q.goal)
    if len(q.roots) == 2:
        earlier = bool(tokens & {"first", "older", "earlier"})
        later = bool(tokens & {"later", "younger", "recently", "longer"})
        if earlier != later:
            field = "span" if "longer" in tokens else ("end" if "died" in tokens else "start")
            terminal = ("min_" if earlier else "max_") + field
        elif "same" in tokens and tokens & {"nationality", "country"}:
            terminal = "same_citizenship"
        else:
            return None
    elif tokens & {"nationality", "country", "citizenship"}:
        terminal = "citizenship"
    elif tokens & {"born", "birth", "die", "died", "death"}:
        first = "birth" if tokens & {"born", "birth"} else "death"
        terminal = first + ("place" if tokens & {"place", "where"} else "date")
    elif tokens & {"spouse", "husband", "wife"}:
        terminal = "spouse"
    elif tokens & {"father", "grandfather"}:
        terminal = "father"
    elif tokens & {"mother", "grandmother"}:
        terminal = "mother"
    else:
        return None
    return via + "." + terminal
