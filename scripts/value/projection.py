"""Predict a field before opening a pair of documents, using past resolutions alone."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from benchmark.protocol import check, hash_value
from scripts.value import compare_passages as links
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.positive import LABELS
from scripts.value.work_study import lookup

PATHS = ("own", "link")
FIELDS = tuple(f"{path}.{k}" for path in PATHS for k in ("first", "second", "difference"))
METHODS = "GPDLNA"


@dataclass(frozen=True)
class Ticket:
    workflow: str
    options: tuple[str, str]
    indices: tuple[int, int]


@dataclass(frozen=True)
class Facts:
    signs: dict[str, str]
    opened: tuple[int, ...]


@dataclass(frozen=True)
class Plan:
    field: str | None = None
    low: str | None = None
    high: str | None = None

    @property
    def path(self) -> str | None:
        return self.field.partition(".")[0] if self.field else None


def identify(question: str, titles: list[str]) -> Ticket | None:
    match = links._match(links.words(question), titles)
    if not match:
        return None
    words, i, first, j, second = match
    return Ticket(hash_value(words), (first, second), (i, j))


def _follow(body: str, exclude: tuple[int, int], titles: list[str]) -> int | None:
    tokens = links.words(body)
    hits = []
    for title, i, _ in links._names(titles):
        if i in exclude:
            continue
        for offset in range(len(tokens) - len(title) + 1):
            if tokens[offset:offset + len(title)] == title:
                hits.append((offset, -len(title), i))
                break
    return min(hits)[-1] if hits else None


def _numeric(text: str) -> list[int]:
    found = [int(s) for s in links.YEAR.findall(text)[:2]]
    return [*found, found[1] - found[0]] if len(found) == 2 else found


def read(ticket: Ticket, titles: list[str], fetch: Callable[[int], str], path: str) -> Facts:
    check(path in PATHS, "Unknown projection")
    a, b = ticket.indices
    first, second = fetch(a), fetch(b)
    opened = (a, b)
    if path == "link":
        i = _follow(first, opened, titles)
        j = _follow(second, opened, titles)
        if i is None or j is None or i == j:
            return Facts({}, opened)
        first, second = fetch(i), fetch(j)
        opened += (i, j)
    x, y = _numeric(first), _numeric(second)
    values = {}
    for n, k in enumerate(("first", "second", "difference")):
        if n < min(len(x), len(y)):
            values[f"{path}.{k}"] = "lt" if x[n] < y[n] else "gt" if x[n] > y[n] else "eq"
    return Facts(values, opened)


def past(held: int, cases: list[Row], labels: Row, *, single: bool = False) -> list[Row]:
    first, prior, _, _ = crossfit(held)
    train = [r for r in cases if r["fold"] in prior]
    check(set(labels.values()) <= set(LABELS)
          and labels.keys() == {r["id"] for r in train} and len(labels) == len(train),
          "Mismatched history")
    return [{"workflow": r["workflow"], "signs": r["signs"], "winner": labels[r["id"]]}
            for r in train if not single or r["fold"] == first]


def decide(policy: Plan, signs: dict[str, str]) -> str | None:
    if policy.field:
        return {"lt": policy.low, "gt": policy.high}.get(signs.get(policy.field, ""))
    return None


def _majority(counts: Counter[str]) -> str | None:
    preferred = max(counts.values(), default=0)
    tied = [name for name, n in counts.items() if n == preferred]
    return tied[0] if len(tied) == 1 and tied[0] in ("left", "right") else None


def plan(records: list[Row], workflow: str, *, classifier: bool = False) -> Plan:
    best = (0, 0)
    picked = Plan()
    prior = [r for r in records if r["workflow"] == workflow]
    for field in FIELDS:
        votes = {
            sign: Counter(q["winner"] for q in prior if q["signs"].get(field) == sign)
            for sign in ("lt", "gt")
        }
        if classifier:
            labels = [(_majority(votes["lt"]), _majority(votes["gt"]))]
        else:
            labels = [("left", "right"), ("right", "left")]
        for low, high in labels:
            good = bad = 0
            for sign, value in (("lt", low), ("gt", high)):
                if value:
                    good += votes[sign][value]
                    bad += votes[sign].total() - votes[sign][value]
            score = (good - 4 * bad, -bad)
            if score > best and (good >= 2 or classifier):
                best = score
                picked = Plan(field, low, high)
    return picked


def select(records: list[Row], workflow: str, signs: dict[str, str]) -> Row:
    """Recompute with the disclosed fields. Live selection uses read() only after plan()."""
    matched = [(r["signs"], r["winner"]) for r in records if r["workflow"] == workflow]
    return {
        "G": decide(plan(records, workflow), signs),
        "D": decide(plan(records, workflow, classifier=True), signs),
        "N": lookup(matched, signs, "nearest"),
        "L": lookup(matched, signs, "mirror"),
    }
