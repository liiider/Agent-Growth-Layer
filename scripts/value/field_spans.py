"""Small excerpt-only candidates for selective reading, without corpus or answer IDs."""

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field

from scripts.value.answer_scoring import tokenize
from scripts.value.candidates import IGNORE, Features, Words

CAP = 96
MONTH = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
DATES = re.compile(rf"\b(?:\d{{1,2}} {MONTH},? \d{{4}}|{MONTH} \d{{1,2}},? \d{{4}})\b")
NUMBER = re.compile(r"\b\d+(?:[.:]\d+)?\b")
NAME = re.compile(
    r"\b[A-ZÀ-Þ][\w’'\-]*(?:[ \t]+(?:(?:and|of|the|in|van|de|von)[ \t]+)?"
    r"[A-ZÀ-Þ][\w’'\-]*){0,5}\b"
)
QUESTIONS = "who whose what when where how why which did do does were was are is".split()
LINKS = (
    "born birth", "died death", "directed director", "writer wrote author written",
    "starring actors actor actress", "married husband wife spouse", "father mother family",
    "country nationality nation", "city town state province", "released published year date",
    "located location based", "son daughter child", "sang singer performed",
    "named called known", "school university college", "founded established",
)
RELATIONS: tuple[frozenset[str], ...] = tuple(frozenset(g.split()) for g in LINKS)
PREPOSITIONS = "by in on from to for at after before of as".split()


def contains(document: Words, key: Words) -> bool:
    return bool(key) and any(x == key[0] and document[i:i + len(key)] == key
                             for i, x in enumerate(document))


@dataclass(frozen=True)
class Hit:
    doc: int
    kind: str
    offset: int
    before: Words
    after: Words


@dataclass
class Option:
    text: str
    documents: set[int] = field(default_factory=set)
    titles: set[int] = field(default_factory=set)
    features: Features = ()


def _pieces(passage: str) -> Iterator[tuple[str, int, str]]:
    title, has_break, _ = passage.partition("\n")
    if has_break and 0 < len(title) <= 120:
        yield "title", 0, title
        stripped = title.partition("(")[0].strip()
        if stripped != title:
            yield "title", 0, stripped
    for kind, pattern in (("date", DATES), ("name", NAME), ("number", NUMBER)):
        for match in pattern.finditer(passage):
            yield kind, match.start(), match[0]
            if kind == "name":
                for bridge in re.finditer(r" (?:and|of|in|the) ", match[0]):
                    yield kind, match.start() + bridge.end(), match[0][bridge.end():]


def _common(query: Words) -> Features:
    terms = set(query)
    return (
        len(query), *(word in terms for word in QUESTIONS), "or" in terms,
        "and" in terms, *(bool(rel & terms) for rel in RELATIONS),
    )


def _near(hit: Hit, focus: set[str]) -> tuple[int, int, int]:
    left, right = [set(words) & focus for words in (hit.before, hit.after)]
    return len(left | right), len(left), len(right)


def _features(
    query: Words, focus: set[str], hits: list[Hit], option: Option, value: Words,
    overlap: list[int], links: list[int], common: Features,
) -> Features:
    core = focus.difference(value)
    proximity, j = max((_near(h, core), -i) for i, h in enumerate(hits))
    nearest = hits[-j]
    before = {w for h in hits for w in h.before[-5:]}
    adjacent = before.union(w for h in hits for w in h.after[:4])
    target = {w for w in value if w not in IGNORE}
    kinds = {h.kind for h in hits}
    places = option.documents
    return (
        *common, len(value), len(option.text), len(places), len(option.titles),
        len({(h.doc, h.offset) for h in hits}), min(places), min(option.titles, default=6),
        *("title" in kinds and i in option.titles for i in range(3)),
        "number" in kinds, "date" in kinds, "name" in kinds,
        value[0].isdigit(), bool(re.fullmatch(r"(1\d{3}|20\d\d)", option.text)),
        any(w.isdigit() for w in value), option.text.isupper(), contains(query, value),
        len(target & focus), len(target - focus), len(focus - target), len(focus),
        min(h.offset for h in hits), nearest.offset, nearest.doc, *proximity,
        max(overlap[i] for i in places), max(links[i] for i in places),
        overlap[nearest.doc], links[nearest.doc],
        *(word in before for word in PREPOSITIONS),
        *(bool(terms & adjacent) for terms in RELATIONS),
        *(bool(terms & adjacent) and bool(terms & focus) for terms in RELATIONS),
    )


def options(question: str, passages: list[str]) -> dict[Words, Option]:
    query = tokenize(question)
    focus = set(query) - IGNORE
    common = _common(query)
    tokens = [tokenize(text) for text in passages]
    overlap = [len(focus.intersection(words)) for words in tokens]
    titles = [tokenize(s.partition("\n")[0]) if "\n" in s else () for s in passages]
    links = [sum(contains(t, name) for j, t in enumerate(tokens) if i != j)
             for i, name in enumerate(titles)]
    evidence: dict[Words, list[Hit]] = defaultdict(list)
    result = {}
    for i, text in enumerate(passages):
        for kind, start, raw in _pieces(text):
            key = tokenize(raw)
            if not key or key == ("unknown",) or len(key) > 12:
                continue
            if len(key) == 1 and key[0] in IGNORE:
                continue
            if key not in result and len(result) >= CAP:
                continue
            end = start + len(raw)
            h = Hit(i, kind, start, tokenize(text[max(0, start - 140):start])[-10:],
                    tokenize(text[end:end + 140])[:10])
            evidence[key].append(h)
            item = result.setdefault(key, Option(raw))
            item.documents.add(i)
            if kind == "title":
                item.titles.add(i)
    for key, choice in result.items():
        choice.features = _features(
            query, focus, evidence[key], choice, key, overlap, links, common,
        )
    return result
