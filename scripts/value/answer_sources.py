"""Create paired prompts from rankings and keep grading references in separate local files."""

import json
import unicodedata
from pathlib import Path

from benchmark.datasets import FILES, SAG, batches
from benchmark.protocol import check, hash_value
from scripts.value.candidates import words
from scripts.value.decisions import Row
from scripts.value.ranking import Entry

ARM_ORDER = "ARSPT"
SAMPLE_SIZE = 100
LIMIT = 800


def identity(name: str, label: str) -> str:
    return hash_value(["public-answers-v1", name, label])


def select(
    name: str, labels: list[str], *, offset: int = 0, count: int = SAMPLE_SIZE,
) -> list[str]:
    check(name in FILES and type(offset) is int and type(count) is int and offset >= 0
          and count > 0 and len(labels) == len(set(labels)) >= offset + count,
          "Missing or duplicate public question IDs")
    return sorted(labels, key=lambda label: identity(name, label))[offset:offset + count]


def excerpt(question: str, text: str, *, article: bool | None = None) -> tuple[str, bool]:
    if len(text.encode()) <= LIMIT:
        return text, False
    heading, separator, body = text.partition("\n")
    if article is False or not separator or (
        article is None and heading.startswith(("user:", "assistant:"))
    ):
        heading, separator, body = "", "", text
    query = set(words(question))
    parts = body.split()
    chunks = (" ".join(parts[i:i + 100]) for i in range(0, len(parts), 50))
    best = max(chunks, key=lambda s: len(query.intersection(words(s))), default="")
    return (heading + separator + best).encode()[:LIMIT].decode(errors="ignore"), True


def prompts_for(
    question: str, docs: list[str], ranked: dict[str, list[int]], *, article: bool | None = None,
) -> Row:
    check(set(ranked) == set(ARM_ORDER[1:]) and bool(question.strip()), "Invalid ranking arms")
    passages: dict[str, list[str]] = {"A": []}
    clipped = {"A": 0}
    by_doc: dict[int, tuple[str, bool]] = {}
    for arm, order in ranked.items():
        check(len(order) == len(set(order)) and all(0 <= i < len(docs) for i in order),
              "Unknown or repeated passage")
        for i in order[:5]:
            if i not in by_doc:
                by_doc[i] = excerpt(question, docs[i], article=article)
        passages[arm] = [by_doc[i][0] for i in order[:5]]
        clipped[arm] = sum(by_doc[i][1] for i in order[:5])
    return {"question": question, "passages": passages, "clipped": clipped}


def _answers(name: str, root: Path) -> dict[str, list[str]]:
    # load_inputs has verified the exact source files and the V0.5 baseline before this step.
    data = json.loads((root / FILES[name][0]).read_bytes())
    if name == "locomo":
        return {f"{row['sample_id']}:{i}": [str(case["answer"])]
                for row in data for i, case in enumerate(row["qa"]) if case["category"] != 5}
    key = {"musique": "id", "longmemeval": "question_id"}.get(name, "_id")
    return {str(case[key]): [str(case["answer"]),
                             *(case["answer_aliases"] if name == "musique" else [])]
            for case in data}


def _title(doc: str) -> str:
    heading = unicodedata.normalize("NFKC", doc.partition("\n")[0])
    return " ".join(heading.split()).casefold()


def prepare(
    root: Path, name: str, entries: list[Entry], rankings: list[dict[str, list[int]]],
    selection: list[Row], *, offset: int = 0, count: int = SAMPLE_SIZE,
) -> tuple[list[Row], dict[str, list[str]], list[set[str]]]:
    labels = [case.id for _, cases in batches(root, name) for case in cases if not case.skip]
    check(len(entries) == len(labels) == len(rankings), "Mismatched public records")
    selected = select(name, labels, offset=offset, count=count)
    chosen = set(selected)
    inputs, groups = {}, []
    index = 0
    for docs, cases in batches(root, name):
        for case in cases:
            if case.skip:
                continue
            row = entries[index]
            check(row.gold == case.gold and labels[index] == case.id, "Question changed")
            if name in SAG:
                groups.append({_title(docs[i]) for i in case.gold})
            if case.id in chosen:
                fixed = row.pool.order[selection[row.fold]["fixed"]]
                context = prompts_for(case.question, docs, {**rankings[index], "S": fixed},
                                      article=name in SAG)
                inputs[case.id] = {"id": identity(name, case.id), **context}
            index += 1
    check(index == len(labels) and inputs.keys() == chosen, "Wrong question subset")
    refs = _answers(name, root)
    return ([inputs[k] for k in selected],
            {identity(name, k): refs[k] for k in selected}, groups)
