"""Question and plain messages only. No identifiers, annotations or answers at this boundary."""

import re
from dataclasses import dataclass
from itertools import zip_longest

from benchmark.protocol import check
from scripts.value.candidates import Catalog, Features, Pool, lexical, question, text_ranks
from scripts.value.decisions import Row

PERSON = re.compile(r"\b(i|my|me|mine|we|our|ours)\b", re.I)
OTHER = re.compile(r"\b(you|your|yours)\b", re.I)
REQUEST = re.compile(r"\b(did you|you (?:once |previously )?(?:said|gave|told|mentioned|"
                     r"suggested|recommended|showed|provided|shared)|your (?:previous|earlier|"
                     r"suggestion|recommendation|response|answer))\b", re.I)
QUANTITY = re.compile(r"\b(how (many|long|much|often)|what (date|time)|when|number)\b", re.I)


@dataclass(frozen=True)
class Message:
    session: int
    user: bool
    body: str


@dataclass(frozen=True)
class Inputs:
    query: str
    messages: tuple[Message, ...]


def visible(raw: Row) -> Inputs:
    query = raw["question"]
    check(isinstance(query, str) and bool(query.strip()), "Expected a question")
    messages = []
    for i, session in enumerate(raw["haystack_sessions"]):
        check(isinstance(session, list) and bool(session), "Missing session")
        for source in session:
            role, body = source["role"], source["content"]
            check(role in ("user", "assistant") and isinstance(body, str), "Unknown message")
            messages.append(Message(i, role == "user", body))
    check(bool(messages), "No history")
    return Inputs(query.strip(), tuple(messages))


@dataclass(frozen=True)
class Signals:
    fixed: dict[str, list[int]]
    local: list[Features]
    speakers: list[Features]
    related: list[Features]

    def pool(self, arm: str) -> Pool:
        check(arm in {"P", "T", "J", "L"}, "Unknown training policy")
        rows = tuple(
            base + (() if arm == "J" else author) + (() if arm == "L" else context)
            for base, author, context in zip(self.local, self.speakers, self.related, strict=True)
        )
        return Pool(tuple(range(len(rows))), rows, {})


def _matches(query: str, docs: list[str], *, anonymous: bool = True) -> list[Features]:
    # No session length or session position is returned to the model.
    catalog = (Catalog("locomo", [": " + d for d in docs]) if anonymous
               else Catalog("longmemeval", docs))
    q = question(catalog, query)
    raw = next(text_ranks(docs, [query]))
    maximum = max(raw.values(), default=1) or 1
    ranks = {idx: i for i, idx in enumerate(raw, 1)}
    out = []
    for i, doc in enumerate(catalog.rows):
        values = lexical(q, doc, raw.get(i, 0) / maximum, ranks.get(i, 1000), 0)
        out.append(tuple(values[j] for j in (0, 1, 2, 3, 5, 7, 10, 11, 18, 22, 24, 25)))
    return out


def _hierarchy(
    inputs: Inputs, groups: list[list[int]], local: list[Features], user_first: bool,
    order: list[int],
) -> list[int]:
    queues = [
        sorted(groups[g], key=lambda i: (
            inputs.messages[i].user != user_first, -local[i][0], i,
        )) for g in order
    ]
    return [i for batch in zip_longest(*queues) for i in batch if i is not None][:10]


def _attribution(query: str, m: Message) -> Features:
    return (
        int(m.user), int(bool(PERSON.search(m.body))), int(bool(OTHER.search(m.body))),
        int(bool(PERSON.search(query))), int(bool(OTHER.search(query))),
        int(bool(REQUEST.search(query))),
    )


def describe(inputs: Inputs) -> Signals:
    q, messages = inputs.query, inputs.messages
    groups: list[list[int]] = [[] for _ in range(messages[-1].session + 1)]
    for i, m in enumerate(messages):
        groups[m.session].append(i)
    local = _matches(q, [m.body for m in messages])
    grouped = ["\n".join(messages[i].body for i in g) for g in groups]
    links = _matches(q, grouped)
    named = ["\n".join(("user: " if messages[i].user else "assistant: ") + messages[i].body
                       for i in g) for g in groups]
    weighted = _matches(q, named, anonymous=False)
    order = sorted(range(len(groups)), key=lambda g: -weighted[g][0])
    raw = sorted(range(len(messages)), key=lambda i: -local[i][2])
    fixed = {
        "B": raw[:10], "U": sorted(raw, key=lambda i: not messages[i].user)[:10],
        "S": _hierarchy(inputs, groups, local, True, order),
        "R": _hierarchy(inputs, groups, local, not REQUEST.search(q), order),
    }
    related: list[Features] = []
    numeric: list[Features] = []
    for i, m in enumerate(messages):
        neighbor = max((local[j][0] for j in (i - 1, i + 1)
                        if 0 <= j < len(messages) and messages[j].session == m.session), default=0)
        related.append((*links[m.session], neighbor))
        numeric.append((*local[i], int(bool(QUANTITY.search(q))), len(m.body.encode()),
                        int(any(c.isdigit() for c in m.body)), int("?" in m.body)))
    return Signals(fixed, numeric, [_attribution(q, m) for m in messages], related)
