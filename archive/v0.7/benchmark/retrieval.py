"""Score ranked evidence IDs without model calls or application database access."""

import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from contextlib import closing
from typing import Any

from .datasets import Batch

Retriever = Callable[[list[str], list[str]], list[list[int]]]
Record = dict[str, Any]
STOP = frozenset(
    "a an the and or of on for is are was were in by at to it from did do does "
    "what which who when where how that this i my me have has had with".split()
)


def search(docs: list[str], queries: list[str]) -> list[list[int]]:
    results = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
        db.executemany("INSERT INTO docs(rowid, body) VALUES (?, ?)", enumerate(docs, 1))
        for query in queries:
            terms = dict.fromkeys(w for w in re.findall(r"[^\W_]+", query.lower()) if w not in STOP)
            expression = " OR ".join(f'"{w}"' for w in list(terms)[:48])
            if not expression:
                results.append([])
                continue
            rows = db.execute(
                "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY rank, rowid LIMIT 10",
                (expression,),
            )
            results.append([row[0] - 1 for row in rows])
    return results


def _summary(records: list[Record]) -> Record:
    skipped = Counter(r["skip"] for r in records if "skip" in r)
    scored = len(records) - skipped.total()
    result: Record = {"total": len(records), "scored": scored, "skipped": dict(skipped)}
    for key in ("recall@5", "recall@10", "all@5", "all@10"):
        result[key] = sum(r.get(key, 0) for r in records) / scored if scored else None
    return result


def evaluate(groups: Iterable[Batch], limit: int | None, retrieve: Retriever = search) -> Record:
    """Limit counts raw questions, including explicitly excluded questions."""
    records: list[Record] = []
    categories: defaultdict[str, list[Record]] = defaultdict(list)
    ids = set()
    for docs, cases in groups:
        if limit is not None:
            cases = cases[:limit - len(records)]
        queries = [case.question for case in cases if not case.skip]
        rankings = retrieve(docs, queries) if queries else []
        if len(rankings) != len(queries):
            raise ValueError("Missing or extra rankings")
        iterator = iter(rankings)
        for case in cases:
            if case.id in ids:
                raise ValueError(f"Duplicate question ID: {case.id}")
            ids.add(case.id)
            record: Record = {"id": case.id, "category": case.category}
            records.append(record)
            categories[case.category].append(record)
            if case.skip:
                record["skip"] = case.skip
                continue
            ranked = next(iterator)[:10]
            if len(set(ranked)) != len(ranked) or any(
                type(i) is not int or not 0 <= i < len(docs) for i in ranked
            ):
                raise ValueError(f"Invalid document ranking for {case.id}")
            record.update(gold=sorted(case.gold), ranked=ranked)
            for k in (5, 10):
                hits = len(case.gold.intersection(ranked[:k]))
                record[f"recall@{k}"] = hits / len(case.gold)
                record[f"all@{k}"] = int(hits == len(case.gold))
        if limit is not None and len(records) >= limit:
            break

    breakdown = {key: _summary(rows) for key, rows in categories.items()}
    return {**_summary(records), "by_category": breakdown, "cases": records}
