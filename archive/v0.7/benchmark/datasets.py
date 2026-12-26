"""Load fixed public datasets. Only document text and questions reach the retriever."""

import hashlib
import json
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SOURCES = json.loads(Path(__file__).with_name("sources.json").read_text(encoding="utf8"))
SAG = ("hotpotqa", "2wikimultihopqa", "musique")
FILES: dict[str, tuple[str, ...]] = {
    **{name: (f"{name}.json", f"{name}_corpus.json") for name in SAG},
    "locomo": ("locomo10.json",),
    "longmemeval": ("longmemeval_s_cleaned.json",),
}


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    category: str
    gold: frozenset[int]
    skip: str = ""


Batch = tuple[list[str], list[Case]]
Row = dict[str, Any]


def verify(root: Path, name: str, download: bool = False) -> dict[str, str]:
    hashes = {}
    for filename in FILES[name]:
        path = root / filename
        source = SOURCES[filename]
        if download and not path.exists():
            root.mkdir(parents=True, exist_ok=True)
            url = source["url"]
            if not url.startswith(("https://raw.githubusercontent.com/", "https://huggingface.co/")):
                raise ValueError(f"Unexpected source for {filename}")
            with urllib.request.urlopen(url, timeout=180) as response:
                data = response.read(source["size"] + 1)
            if len(data) != source["size"] or hashlib.sha256(data).hexdigest() != source["sha256"]:
                raise ValueError(f"Download size or SHA-256 mismatch: {filename}")
            with path.open("xb") as stream:
                stream.write(data)
            del data
        if not path.is_file():
            raise FileNotFoundError(f"Missing {path}. Run with --download first.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != source["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {path}. Existing file left untouched.")
        hashes[filename] = digest
    return hashes


def _load(path: Path) -> list[Row]:
    with path.open(encoding="utf8") as stream:
        return json.load(stream)


def _case(key, row, category, expected, positions, skip="") -> Case:
    if not skip and not expected:
        skip = "no_evidence"
    if not skip and not all(item in positions for item in expected):
        skip = "invalid_evidence"
    gold = frozenset() if skip else frozenset(positions[item] for item in expected)
    return Case(str(key), row["question"].strip(), str(category), gold, skip)


def _passages(root: Path, name: str, rows: list[Row]) -> Batch:
    corpus = _load(root / FILES[name][1])
    docs = list(dict.fromkeys(f"{p['title'].strip()}\n{p['text']}" for p in corpus))
    positions = {doc: i for i, doc in enumerate(docs)}
    cases = []
    for row in rows:
        if name == "musique":
            expected = [
                p["title"] + "\n" + (p.get("paragraph_text") or p.get("text") or "")
                for p in row["paragraphs"] if p["is_supporting"]
            ]
            key = row["id"]
            category = key.split("_")[0]
        else:
            titles = {fact[0] for fact in row["supporting_facts"]}
            separator = "" if name == "hotpotqa" else " "
            expected = [
                title + "\n" + separator.join(parts)
                for title, parts in row["context"] if title in titles
            ]
            key, category = row["_id"], row["type"]
        cases.append(_case(key, row, category, expected, positions))
    return docs, cases


def _dialogue(row: Row) -> Batch:
    turns = [
        turn for key, session in row["conversation"].items()
        if key.startswith("session_") and isinstance(session, list)
        for turn in session
    ]
    docs = [f"{turn['speaker']}: {turn['text']}" for turn in turns]
    positions = {turn["dia_id"]: i for i, turn in enumerate(turns)}
    cases = [
        _case(f"{row['sample_id']}:{i}", q, q["category"], q.get("evidence"), positions,
              "adversarial" if q["category"] == 5 else "")
        for i, q in enumerate(row["qa"])
    ]
    return docs, cases


def _history(row: Row) -> Batch:
    # The upstream session IDs sometimes contain "answer_". Never index those IDs.
    sessions = {}
    for key, turns in zip(row["haystack_session_ids"], row["haystack_sessions"], strict=True):
        text = "\n".join(f"{turn['role']}: {turn['content']}" for turn in turns)
        if sessions.setdefault(key, text) != text:
            raise ValueError(f"Conflicting session ID in {row['question_id']}")
    positions = {key: i for i, key in enumerate(sessions)}
    qid = row["question_id"]
    case = _case(qid, row, row["question_type"], row["answer_session_ids"], positions,
                 "abstention" if qid.endswith("_abs") else "")
    return list(sessions.values()), [case]


def batches(root: Path, name: str) -> Iterator[Batch]:
    rows = _load(root / FILES[name][0])
    if name in SAG:
        yield _passages(root, name, rows)
    else:
        for row in rows:
            yield _dialogue(row) if name == "locomo" else _history(row)
