"""Recover two read-only suggestions at the end of each B import day."""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple, TextIO

from .bounds import Case, Cell

_FIELDS = (
    "importDate",
    "debitOrCredit",
    "amount",
    "valueDate",
    "currencyCode",
    "account",
    "transactionReferences",
    "transactionAttributes",
)
COLUMNS = [
    "matchId",
    "matchDate",
    "matchRule",
    "matchedBy",
    "wasPreviouslyMismatched",
    "A_transactionType",
    "A_id",
    "A_allocation",
    *("A_" + f for f in _FIELDS),
    "B_transactionType",
    "B_id",
    *("B_" + f for f in _FIELDS),
    "targetAllocation",
]

Block = tuple[str, str, Decimal]
Option = tuple[int, int, str]  # opaque key within this query, day distance, reference


class Entry(NamedTuple):
    day: date
    value: date
    block: Block
    reference: str


@dataclass
class Batch:
    ledger: dict[Block, list[tuple[Entry, str]]]
    earliest: dict[str, date]
    statements: list[Entry]
    answers: list[frozenset[str]]
    audit: Counter[str]


def targets(text: str) -> frozenset[str]:
    if not text:
        return frozenset()
    keys = text[1:-1].split(",") if text.startswith("[") and text.endswith("]") else [text]
    if any(not k.strip() or set(k).intersection('[],"') for k in keys):
        raise ValueError("Ambiguous target encoding")
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate target")
    return frozenset(keys)


def _entry(r: dict[str, str], side: str) -> Entry:
    prefix = side + "_"
    account, currency = r[prefix + "account"], r[prefix + "currencyCode"]
    amount = Decimal(r[prefix + "amount"])
    if not amount.is_finite() or not account.strip() or not currency.strip():
        raise ValueError("Unknown block")
    positive = "CR" if side == "A" else "DR"
    direction = r[prefix + "debitOrCredit"]
    if direction not in ("CR", "DR") or (direction == positive) != (amount >= 0):
        raise ValueError("Inconsistent transaction direction")
    return Entry(
        date.fromisoformat(r[prefix + "importDate"]),
        date.fromisoformat(r[prefix + "valueDate"]),
        (account, currency, amount),
        r[prefix + "transactionReferences"],
    )


def read(stream: TextIO) -> Batch:
    """Accept the pinned export format only. Never pass group membership to lookup."""
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != COLUMNS:
        raise ValueError("Unexpected BenchRec header")
    audit: Counter[str] = Counter()
    batch = Batch(defaultdict(list), {}, [], [], audit)
    groups: dict[str, set[str]] = defaultdict(set)
    gold_groups: list[str] = []
    seen: dict[tuple[str, str], list[str]] = {}
    for fields in reader:
        audit["rows"] += 1
        try:
            r = dict(zip(COLUMNS, fields, strict=True))
            if (r["A_transactionType"], r["B_transactionType"]) not in (("A", ""), ("", "B")):
                raise ValueError("Ambiguous side")
            side = r["A_transactionType"] or r["B_transactionType"]
            uid = (side, r[side + "_id"])
            if not uid[1].strip():
                raise ValueError("Missing ID")
            if uid in seen:
                if seen[uid] != fields:
                    raise ValueError("Conflicting rows")
                audit["duplicate_rows"] += 1
                continue
            seen[uid] = fields
            tx = _entry(r, side)
            audit[side] += 1
            audit["import_after_match"] += tx.day > date.fromisoformat(r["matchDate"])
            audit[side + "_value_after_import"] += tx.value > tx.day
            if side == "A":
                key = r["A_allocation"]
                if not key.strip():
                    raise ValueError("Missing key")
                batch.ledger[tx.block].append((tx, key))
                batch.earliest[key] = min(tx.day, batch.earliest.get(key, tx.day))
                groups[r["matchId"]].add(key)
            else:
                batch.statements.append(tx)
                batch.answers.append(targets(r["targetAllocation"]))
                gold_groups.append(r["matchId"])
        except (ValueError, InvalidOperation):
            raise ValueError(f"Unresolvable row at line {reader.line_num}") from None
    audit["distinct_keys"] = len(batch.earliest)
    audit["group_conflicts"] = sum(
        groups.get(g, set()) != set(answer)
        for g, answer in zip(gold_groups, batch.answers, strict=True)
    )
    return batch


def _grams(text: str) -> set[str]:
    normalized = text.strip().casefold()
    return {normalized[i : i + 3] for i in range(len(normalized) - 2)}


def _unique(scores: dict[int, int] | dict[int, Fraction]) -> int | None:
    highest = max(scores.values())
    winners = [key for key, score in scores.items() if score == highest]
    return winners[0] if len(winners) == 1 else None


def choices(reference: str, options: list[Option]) -> tuple[int | None, int | None]:
    if not options:
        return None, None
    proximity: dict[int, int] = {}
    for k, d, _ in options:
        proximity[k] = max(proximity.get(k, -d), -d)
    baseline = _unique(proximity)
    if len(proximity) == 1:
        return baseline, baseline
    query = _grams(reference)
    scores: dict[int, Fraction] = {}
    for k, _, text in options:
        other = _grams(text)
        overlap = len(query & other)
        if overlap:
            score = Fraction(overlap, len(query) + len(other) - overlap)
            scores[k] = max(score, scores.get(k, Fraction()))
    winner = _unique(scores) if scores else None
    return baseline, baseline if winner is None else winner


class Proposal(NamedTuple):
    day: date
    cell: Cell | None
    before: str | None
    after: str | None
    candidates: frozenset[str]
    rows: int
    a_bytes: int
    b_bytes: int


def _propose(b: Entry, postings: list[tuple[Entry, str]]) -> Proposal:
    nearest: dict[str, int] = {}
    visible: list[tuple[str, int, Entry]] = []
    for a, key in postings:
        if a.day > b.day:
            continue
        distance = abs((a.value - b.value).days)
        if distance <= 7:
            nearest[key] = min(nearest.get(key, distance), distance)
            visible.append((key, distance, a))

    codes = {key: i for i, key in enumerate(nearest)}
    names = list(nearest)
    flag = b.reference if len(codes) >= 2 else ""
    eligible = len(flag.strip().casefold()) >= 3
    cell = None
    if eligible:
        first, second = sorted(nearest.values())[:2]
        cell = Cell(min(3, len(codes)), first == 0, min(second - first, 2))
    options = [(codes[key], d, a.reference if eligible else "") for key, d, a in visible]
    before, after = choices(flag if eligible else "", options)
    return Proposal(
        b.day,
        cell,
        names[before] if before is not None else None,
        names[after] if after is not None else None,
        frozenset(names),
        len(visible),
        sum(len(ref.encode()) for _, _, ref in options),
        len(flag.encode()),
    )


def _status(key: str | None, gold: frozenset[str]) -> str:
    if key is None:
        return "pass"
    if not gold:
        return "unknown"
    return "hit" if key in gold else "wrong"


def replay(batch: Batch) -> tuple[list[Case], Counter[str]]:
    # Freeze all proposed keys before the scorer can see any target.
    proposals = [_propose(b, batch.ledger.get(b.block, [])) for b in batch.statements]
    stats = batch.audit.copy()
    cases: list[Case] = []
    for p, gold in zip(proposals, batch.answers, strict=True):
        stats["blank" if not gold else "single" if len(gold) == 1 else "multi"] += 1
        stats["flag_bytes"] += p.b_bytes
        stats["flag_rows"] += len(p.candidates) > 1
        stats["candidate_rows"] += p.rows
        stats[
            "no_candidate"
            if not p.candidates
            else "one_key"
            if len(p.candidates) == 1
            else "several_keys"
        ] += 1
        before, after = _status(p.before, gold), _status(p.after, gold)
        if gold:
            if p.candidates & gold:
                stats["reachable"] += 1
                stats[f"reachable_{before}"] += 1
            elif not gold.issubset(batch.earliest):
                stats["missing_from_export"] += 1
            elif all(batch.earliest[k] > p.day for k in gold):
                stats["not_yet_visible"] += 1
            else:
                stats["outside_filter"] += 1
        stats[f"{before}_to_{after}"] += 1
        cases.append(
            Case(
                p.day,
                p.cell,
                before,
                after,
                p.before != p.after,
                len(gold),
                p.rows,
                p.a_bytes,
                p.b_bytes,
            )
        )
    return cases, stats
