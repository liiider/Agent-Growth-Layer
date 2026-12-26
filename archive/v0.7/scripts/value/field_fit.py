"""Cross-fit the existing binary learner on candidates in already authorized excerpts."""

from collections import Counter
from dataclasses import dataclass
from typing import Any

from benchmark.protocol import check, hash_value
from scripts.value import answers, fact_reader, field_spans, ranking
from scripts.value import compare_passages as cp
from scripts.value.answer_scoring import tokenize
from scripts.value.candidates import Pool, Words
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit

METHODS = ("personal", "team", "rotated")
Refs = dict[str, list[str]]


@dataclass(frozen=True)
class Sample:
    key: str
    fold: int
    prompt: str
    pool: Pool
    words: tuple[Words, ...]
    docs: tuple[tuple[int, ...], ...]
    expert: Words | None


def sample(key: str, fold: int, query: str, passages: list[str]) -> Sample:
    prompt = hash_value(answers.render({"question": query, "passages": {"S": passages}}, "S"))
    result = field_spans.options(query, passages)
    values = list(result.values())
    pool = Pool(tuple(range(len(result))), tuple(r.features for r in values), {})
    docs = tuple(tuple(sorted(r.documents)) for r in values)
    pair = cp.extract(query, passages)
    expert = None
    if pair:
        pick = fact_reader.alternatives(query, passages)["repair"]["expert"]
        if pick:
            expert = tokenize(pair.options[int(pick == "right")])
    return Sample(key, fold, prompt, pool, tuple(result), docs, expert)


def examples(tasks: list[Sample], refs: Refs, *, rotate: bool) -> list[ranking.Entry]:
    check({q.key for q in tasks} == refs.keys() and len(tasks) == len(refs),
          "Incorrect training boundary")
    rows = []
    for index, query in enumerate(tasks):
        source = tasks[index - 1] if rotate else query
        exact = {tokenize(text) for text in refs[source.key]}
        good = frozenset(i for i, text in enumerate(query.words) if text in exact)
        rows.append(ranking.Entry(query.pool, good, query.fold))
    return rows


def best(task: Sample, scores: dict[int, int]) -> tuple[Words | None, int, int]:
    check(set(scores) == set(task.pool.ids) and all(type(n) is int and 0 <= n <= 1000
          for n in scores.values()), "Incomplete feature scoring")
    if not scores:
        return None, -1, -1
    top = sorted(scores, key=scores.__getitem__, reverse=True)
    first = scores[top[0]]
    other = scores[top[1]] if len(top) > 1 else -1
    return task.words[top[0]] if first > other else None, first, other


def threshold(checked: list[list[Any]]) -> int | None:
    counts: Counter[int] = Counter()
    wins: Counter[int] = Counter()
    for high, success in checked:
        check(type(high) is int and 0 <= high <= 1000 and type(success) is bool,
              "Invalid calibration")
        counts[high] += 1
        wins[high] += success
    chosen = None
    n = correct = 0
    for value in sorted(counts, reverse=True):
        n += counts[value]
        correct += wins[value]
        if n >= 8 and 5 * correct >= 4 * n:
            chosen = value
    return chosen


def _predict(
    history: list[Sample], labels: Refs, test: list[Sample], method: str,
) -> tuple[Row, dict[str, tuple[Words | None, int, int]]]:
    train = examples(history, labels, rotate=method == "rotated")
    positives = sum(len(e.gold) for e in train)
    size = sum(len(e.pool.ids) for e in train)
    if positives in (0, size):
        meta = {"relevant": positives, "samples": size, "artifact": None}
        return meta, {row.key: (None, -1, -1) for row in test}
    scores: list[dict[int, int]] = []
    _, meta = ranking.learn(train, [r.pool for r in test], scores_out=scores)
    return meta, {q.key: best(q, s) for q, s in zip(test, scores, strict=True)}


def run(
    tasks: list[Sample], earlier: Refs, calibration: Refs, held: int,
) -> tuple[Row, Row, Row]:
    single, train, valid, _ = crossfit(held)
    check(len({r.key for r in tasks}) == len(tasks)
          and earlier.keys() == {r.key for r in tasks if r.fold in train}
          and calibration.keys() == {r.key for r in tasks if r.fold == valid},
          "Training or calibration leakage")
    targets = [r for r in tasks if r.fold in (held, valid)]
    observed = [r for r in targets if r.fold == held]
    samples: Row = {}
    facts: Row = {}
    for r in observed:
        facts[r.key] = {"expert": r.expert}
        samples[r.key] = {"prompt": r.prompt, "n": len(r.words),
                          "expert": hash_value(r.expert) if r.expert else None}
    audit = {}
    for method in METHODS:
        parts = (single,) if method == "personal" else train
        history = [q for q in tasks if q.fold in parts]
        labels = {r.key: earlier[r.key] for r in history}
        model, predictions = _predict(history, labels, targets, method)
        known = {tokenize(text) for row in labels.values() for text in row}
        rows, scored = [], []
        for q in targets:
            value, high, other = predictions[q.key]
            if q.fold == valid:
                correct = value in {tokenize(s) for s in calibration[q.key]} if value else None
                rows.append([q.key, high, other, correct])
                if value:
                    scored.append([high, correct])
            else:
                index = q.words.index(value) if value else None
                facts[q.key][method] = value
                samples[q.key][method] = {
                    "value": hash_value(value) if value else None, "top": high, "next": other,
                    "source": list(q.docs[index]) if index is not None else [],
                    "known": bool(value and value in known),
                }
        audit[method] = {"model": model, "validation": rows, "floor": threshold(scored),
                         "fit": list(parts), "tasks": len(history)}
    return audit, samples, facts
