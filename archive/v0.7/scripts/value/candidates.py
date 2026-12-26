"""Public evidence features from raw text. No access to question IDs or judgments."""

import math
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from itertools import pairwise

from benchmark.datasets import FILES, SAG
from benchmark.retrieval import STOP

FIXED = ("raw", "lexical", "linked", "fusion")
TOKEN = re.compile(r"[^\W_]+")
IGNORE = STOP | frozenset(
    "why where whom whose how named name as also by have most if was were would does to "
    "i me my we us you she he her his it their they other both two from during earlier first "
    "than or under which could can when been all about get tell at with by are very".split()
)
Words = tuple[str, ...]
Features = tuple[float, ...]


@dataclass(frozen=True)
class Pool:
    ids: tuple[int, ...]
    features: tuple[Features, ...]
    order: dict[str, list[int]]


def words(text: str) -> Words:
    return tuple(w for w in TOKEN.findall(text.lower()) if w not in IGNORE and len(w) <= 80)


def text_ranks(docs: list[str], queries: list[str]) -> Iterator[dict[int, float]]:
    """Use the exact original lexical baseline but keep a deeper candidate pool."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
        db.executemany("INSERT INTO docs(rowid, body) VALUES (?, ?)", enumerate(docs, 1))
        for query in queries:
            tokens = dict.fromkeys(w for w in TOKEN.findall(query.lower()) if w not in STOP)
            expression = " OR ".join(f'"{w}"' for w in list(tokens)[:48])
            if not expression:
                yield {}
                continue
            rows = db.execute(
                "SELECT rowid, rank FROM docs WHERE docs MATCH ? ORDER BY rank, rowid LIMIT 80",
                (expression,),
            )
            yield {row[0] - 1: -row[1] for row in rows}


@dataclass(frozen=True)
class Text:
    tokens: Words
    counts: Counter[str]
    heading: Words
    focus: frozenset[str]
    phrases: frozenset[tuple[str, str]]


def parse(source: str, raw: str) -> Text:
    tokens = words(raw)
    title: Words = ()
    if source in SAG:
        title = words(raw.partition("\n")[0].split("(")[0])
        focus = frozenset(title)
    elif source == "longmemeval":
        turns = [s[5:] for s in raw.splitlines() if s.startswith("user:")]
        focus = frozenset(words(" ".join(turns)))
    else:
        focus = frozenset(words(raw.partition(":")[2]))
    return Text(tokens, Counter(tokens), title, focus, frozenset(pairwise(tokens)))


class Catalog:
    def __init__(self, source: str, docs: list[str]) -> None:
        self.source = source
        self.rows = [parse(source, raw) for raw in docs]
        frequency: Counter[str] = Counter()
        self.names: dict[Words, list[int]] = defaultdict(list)
        self.lengths: dict[str, set[int]] = defaultdict(set)
        for i, doc in enumerate(self.rows):
            frequency.update(doc.counts.keys())
            title = doc.heading
            first = next(iter(title), "")
            if 1 <= len(title) <= 12 and (len(title) > 1 or len(first) >= 4):
                self.names[title].append(i)
                self.lengths[first].add(len(title))
        self.idf = {t: 1 + math.log((len(docs) + 1) / (n + 1)) for t, n in frequency.items()}
        self.cache: dict[int, dict[int, float]] = {}

    def mentions(self, tokens: Words) -> dict[int, float]:
        result = {}
        for start, first in enumerate(tokens):
            for n in sorted(self.lengths.get(first, ())):
                if start + n > len(tokens):
                    continue
                hits = self.names.get(tokens[start:start + n], ())
                for idx in hits:
                    strength = min(1.0, 0.45 + 0.23 * n) / math.sqrt(len(hits))
                    result[idx] = max(result.get(idx, 0.0), strength)
        return result

    def links(self, idx: int) -> dict[int, float]:
        if self.source == "locomo":
            return {i: 1 / abs(i - idx) for i in range(idx - 2, idx + 3)
                    if i != idx and 0 <= i < len(self.rows)}
        if self.source not in SAG:
            return {}
        if idx not in self.cache:
            self.cache[idx] = self.mentions(self.rows[idx].tokens)
        return self.cache[idx]


@dataclass(frozen=True)
class Question:
    tokens: Words
    weights: dict[str, float]
    proper: frozenset[str]
    phrases: tuple[tuple[str, str], ...]


def question(catalog: Catalog, text: str) -> Question:
    terms = words(text)
    proper = frozenset(w.lower() for w in TOKEN.findall(text)
                       if w[0].isupper() and w.lower() not in IGNORE)
    weights = {t: catalog.idf[t] for t in terms if t in catalog.idf}
    return Question(terms, weights, proper, tuple(pairwise(terms)))


def lexical(q: Question, doc: Text, rel: float, rank: int, exact: float) -> Features:
    matched = [w for w in q.weights if w in doc.counts]
    hits = set(matched)
    count, total = max(1, len(q.weights)), sum(q.weights.values()) or 1
    coverage = sum(q.weights[t] for t in matched) / total
    focus = sum(q.weights[t] for t in q.weights if t in doc.focus) / total
    quoted = sum(pair in doc.phrases for pair in q.phrases) / max(1, len(q.phrases))
    heading = len(hits.intersection(doc.heading)) / max(1, len(set(doc.heading)))
    entity = len(q.proper & hits) / max(1, len(q.proper))
    tf = sum(math.log1p(doc.counts[t]) * q.weights[t] for t in matched) / total
    score = 0.5 * rel + 0.3 * coverage + 0.3 * focus + 0.18 * quoted + 0.36 * exact
    return (
        score, rel, 1 / rank, coverage, focus, quoted, heading, entity, tf, exact,
        len(hits) / count, len(hits), len(doc.tokens), len(doc.counts), len(doc.heading),
        len(q.weights), len(q.proper), len(q.proper.intersection(doc.focus)),
        max((q.weights[t] for t in matched), default=0.0), len(doc.focus),
        len(hits) / math.sqrt(1 + len(doc.counts)), len(hits.intersection(doc.focus)),
        sum(t.isdigit() for t in matched), max((doc.counts[t] for t in matched), default=0),
        int(bool(matched and q.tokens[0] in hits)), int(bool(matched and q.tokens[-1] in hits)),
    )


def _rank(scores: dict[int, float]) -> list[int]:
    return sorted(scores, key=lambda i: (-scores[i], i))


def pool(catalog: Catalog, text: str, raw: dict[int, float]) -> Pool:
    q = question(catalog, text)
    titles = catalog.mentions(q.tokens)
    ranks = {idx: i for i, idx in enumerate(raw, 1)}
    max_raw = max(raw.values(), default=1) or 1

    def describe(i: int) -> Features:
        return lexical(q, catalog.rows[i], raw.get(i, 0.0) / max_raw,
                       ranks.get(i, 1000), titles.get(i, 0.0))

    base = list(dict.fromkeys([*raw, *_rank(titles)[:12]]))
    initial = {i: describe(i) for i in base}
    seeds = _rank({i: v[0] for i, v in initial.items()})[:6]
    connections: dict[int, float] = {}
    degree: Counter[int] = Counter()
    for position, seed in enumerate(seeds):
        for i, weight in catalog.links(seed).items():
            if i != seed:
                strength = weight * initial[seed][0] / (1 + position * 0.45)
                connections[i] = max(connections.get(i, 0.0), strength)
                degree[i] += 1
    for i in _rank(connections)[:32]:
        if i not in initial:
            initial[i] = describe(i)
    top = catalog.rows[seeds[0]].counts if seeds else {}
    fresh = {w: v for w, v in q.weights.items() if w not in top}
    lexical_scores = {i: v[0] for i, v in initial.items()}
    expanded = {}
    features = {}
    for i, values in initial.items():
        doc = catalog.rows[i]
        via = connections.get(i, 0.0)
        extra = sum(w for t, w in fresh.items() if t in doc.counts) / (sum(fresh.values()) or 1)
        reverse = 0.0
        if catalog.source in SAG:
            links = catalog.links(i)
            reverse = max((links.get(s, 0.0) / (j + 1)
                           for j, s in enumerate(seeds) if s != i), default=0)
        linked = values[0] + 0.52 * via + 0.2 * extra + 0.22 * reverse
        expanded[i] = linked
        features[i] = (*values, via, degree[i], extra, reverse, linked, len(fresh))
    order = {"raw": list(raw), "lexical": _rank(lexical_scores), "linked": _rank(expanded)}
    fusion: dict[int, float] = defaultdict(float)
    for ranking in order.values():
        for pos, idx in enumerate(ranking, 1):
            fusion[idx] += 1 / (15 + pos)
    order["fusion"] = _rank(dict(fusion))
    return Pool(tuple(features), tuple(features.values()), {k: v[:10] for k, v in order.items()})


def retrieve(source: str, docs: list[str], queries: list[str]) -> list[Pool]:
    if source not in FILES:
        raise ValueError("Unknown source")
    if not queries:
        return []
    catalog = Catalog(source, docs)
    return [pool(catalog, query, raw) for query, raw
            in zip(queries, text_ranks(docs, queries), strict=True)]
