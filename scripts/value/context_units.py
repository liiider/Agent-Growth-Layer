"""Select original spans from a single authorized list, without a generative summarizer."""

import re
from collections import Counter
from dataclasses import dataclass
from itertools import groupby, pairwise

from benchmark.protocol import check
from scripts.value.answer_scoring import tokenize
from scripts.value.candidates import TOKEN, Features, Pool, words

PERCENT = 42
CUTS = "HWEC"
_QUERY = "who when where what why how many which did does is are was were before after both".split()
_CUES = "born died film directed spouse released city university years month name located".split()
_SENTENCE = re.compile(
    r"(?<!\b[A-Z]\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bSt\.)(?<=[.!?])\s+(?=\S)"
)
_SPEAKER = re.compile(r"^([^\n:]{1,50}:\s+)(.+)$")
_TURN = re.compile(r"\n+|(?<=\s)(?=(?:assistant|user):\s)")


@dataclass(frozen=True)
class Piece:
    doc: int
    turn: int
    offset: int
    prefix: str
    body: str


@dataclass(frozen=True)
class Frame:
    texts: list[str]
    pieces: list[Piece]
    fragments: Pool
    documents: Pool
    matches: tuple[frozenset[str], ...]
    fixed: tuple[float, ...]


@dataclass(frozen=True)
class Plan:
    passages: list[str]
    indices: tuple[int, ...]
    size: int
    budget: int
    fallback: bool


def _split(doc: int, text: str, article: bool) -> list[Piece]:
    lines = [text] if article else [part for part in _TURN.split(text) if part.strip()]
    result = []
    for turn, line in enumerate(lines):
        prefix, body = "", line.strip()
        if article and "\n" in body and body.partition("\n")[2].strip():
            title, _, body = body.partition("\n")
            prefix = title + "\n"
        elif not article and (match := _SPEAKER.match(body)):
            prefix, body = match.groups()
        for offset, sentence in enumerate(_SENTENCE.split(body.strip())):
            result.append(Piece(doc, turn, offset, prefix, sentence))
    return result


def _hits(text: str, query: set[str], proper: set[str], phrases: set[tuple[str, str]]) -> Features:
    tokens = words(text)
    hits = query.intersection(tokens)
    return (
        len(tokens), len(hits), len(hits) / max(1, len(query)),
        len(hits) / max(1, len(set(tokens))), len(phrases.intersection(pairwise(tokens))),
        len(proper.intersection(tokens)) / max(1, len(proper)),
        len(re.findall(r"\b\d{4}\b", text)), len(re.findall(r"\d+", text)),
        sum(t[:1].isupper() for t in TOKEN.findall(text)), len(text.encode()),
        *[int(w in tokens) for w in _CUES],
    )


def _pool(vectors: list[Features]) -> Pool:
    return Pool(tuple(range(len(vectors))), tuple(vectors), {})


def extract(question: str, texts: list[str], article: bool) -> Frame:
    check(1 <= len(texts) <= 5 and all(s.strip() for s in texts), "Missing source material")
    tokens = words(question)
    query = set(tokens)
    proper = {w.lower() for w in TOKEN.findall(question) if w[0].isupper()} & query
    phrases = set(pairwise(tokens))
    ask = set(tokenize(question))
    cues = tuple(int(w in ask) for w in _QUERY)
    parts = [_split(i, t, article) for i, t in enumerate(texts)]
    titles = [set(words(p[0].prefix)) for p in parts]
    by_doc = [set(words(t)) for t in texts]
    counts = Counter(t for ts in by_doc for t in ts)
    fragments, documents, fixed, pieces, matches = [], [], [], [], []
    for rank, (rows, text) in enumerate(zip(parts, texts, strict=True)):
        others = [t for i, t in enumerate(titles) if i != rank and t]
        title_match = len(titles[rank] & query) / max(1, len(titles[rank]))
        linked = sum(t <= by_doc[rank] for t in others)
        incoming = sum(titles[rank] <= t for t in by_doc) - 1 if titles[rank] else 0
        document = (
            rank, len(rows), len(query), *cues, title_match, linked, incoming,
            *_hits(text, query, proper, phrases),
        )
        documents.append(document)
        for pos, p in enumerate(rows):
            body = set(words(p.body))
            hits = _hits(p.body, query, proper, phrases)
            bridge = sum(t <= body for t in others)
            shared = sum(counts[w] > 1 for w in body - query)
            user = p.prefix.strip().lower() == "user:"
            fixed.append(
                0.40 / (rank + 1) ** 0.8 + 0.14 * (pos == 0)
                + 0.11 * title_match + 0.26 * hits[2] + 0.10 * hits[5]
                + 0.10 * min(1, hits[4]) + 0.14 * min(1, bridge) + 0.06 * user
            )
            fragments.append((
                *document, pos, p.offset, p.turn, int(user), shared, bridge,
                int(p.prefix.strip().lower() == "assistant:"), *hits,
            ))
            matches.append(frozenset(query & (body | titles[rank])))
            pieces.append(p)
    return Frame(texts, pieces, _pool(fragments), _pool(documents), tuple(matches), tuple(fixed))


def labels(frame: Frame, outcomes: list[str]) -> frozenset[int]:
    """Weak training signals, including zero matches. Never used on a live target."""
    known = {tokenize(t) for t in outcomes} - {(), ("unknown",), ("yes",), ("no",)}
    positive = set()
    for i, piece in enumerate(frame.pieces):
        tokens = tokenize(piece.body)
        if piece.offset == 0 and piece.prefix.endswith("\n") and tokenize(piece.prefix) in known:
            positive.add(i)
        if any(tokens[j:j + len(a)] == a for a in known for j in range(len(tokens))):
            positive.add(i)
    return frozenset(positive)


def _relative(values: dict[int, int], pool: Pool) -> tuple[float, ...]:
    check(set(values) == set(pool.ids) and all(0 <= v <= 1000 for v in values.values()),
          "Incomplete prior scores")
    maximum = max(1, *values.values())
    return tuple(values[i] / maximum for i in pool.ids)


def score(
    frame: Frame, arm: str, answers: dict[int, int], references: dict[int, int],
) -> tuple[float, ...]:
    check(arm in tuple(CUTS), "Unknown compression arm")
    if arm == "H":
        return frame.fixed
    spans = _relative(answers, frame.fragments) if arm in "WC" else ()
    docs = _relative(references, frame.documents) if arm in "EC" else ()
    if arm == "W":
        return tuple(0.35 * h + 0.65 * spans[i] for i, h in enumerate(frame.fixed))
    if arm == "E":
        return tuple(0.5 * h + 0.5 * docs[frame.pieces[i].doc] for i, h in enumerate(frame.fixed))
    return tuple(0.25 * h + 0.45 * spans[i] + 0.30 * docs[frame.pieces[i].doc]
                 for i, h in enumerate(frame.fixed))


def present(frame: Frame, indices: set[int]) -> list[str]:
    """Restore original order. Never splice non-adjacent quotes into a single sentence."""
    passages = []
    for _, group in groupby((frame.pieces[i] for i in sorted(indices)), key=lambda p: p.doc):
        lines = []
        previous = None
        for step, turn in groupby(group, key=lambda p: p.turn):
            first, *rest = turn
            if previous is not None and step > previous + 1:
                lines.append("…")
            previous = step
            line = first.prefix + ("… " if first.offset else "") + first.body
            last = first.offset
            for piece in rest:
                line += (" " if piece.offset == last + 1 else " … ") + piece.body
                last = piece.offset
            lines.append(line)
        passages.append("\n".join(lines))
    return passages


def size(texts: list[str]) -> int:
    return len("\n\n".join(texts).encode())


def select(frame: Frame, scores: tuple[float, ...]) -> Plan:
    check(len(frame.pieces) == len(scores) > 0, "Missing scores")
    budget = PERCENT * size(frame.texts) // 100
    picked: set[int] = set()
    covered: set[str] = set()
    docs: set[int] = set()
    cost = 0
    while True:
        choices = []
        for i, p in enumerate(frame.pieces):
            if i in picked:
                continue
            total = size(present(frame, picked | {i}))
            if total > budget:
                continue
            extra = 0.04 * min(3, len(frame.matches[i] - covered)) + 0.10 * (p.doc not in docs)
            weight = (scores[i] + extra) / max(1.0, (total - cost) / 96) ** 0.25
            choices.append((weight, -i, total))
        if not choices:
            break
        _, neg, cost = max(choices)
        picked.add(-neg)
        covered.update(frame.matches[-neg])
        docs.add(frame.pieces[-neg].doc)
    if not picked:
        kept = tuple(i for i, part in enumerate(frame.pieces) if part.doc == 0)
        return Plan(frame.texts[:1], kept, size(frame.texts[:1]), budget, True)
    return Plan(present(frame, picked), tuple(sorted(picked)), cost, budget, False)
