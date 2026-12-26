import hashlib
import json

import pytest

from benchmark.datasets import Case
from scripts.value import context_sources as feeds


def test_official_order_is_preserved_with_exact_recall_and_whitespace_accounting():
    docs = [f"Title{i}\nLong  name" for i in range(10)]
    returned = [d.replace("  ", " ") if i == 1 else d for i, d in enumerate(docs)]
    cases = [Case("a", "Question", "demo", frozenset({0, 1}))]
    row = {"dataset_sample_id": "a", "retrieved_docs": returned,
           "metrics": {f"Recall@{k}": 0.5 for k in (1, 2, 5, 10)},
           "untrusted": "must not enter sources"}
    sources, audit = feeds.align(docs, cases, [row])
    assert sources == {"a": tuple(returned)}
    assert audit["spacing"] == 1 and audit["metrics"]["Recall@2"] == 0.5
    assert audit["metrics"]["AllEvidence@5"] == 0
    with pytest.raises(ValueError):
        feeds.align(docs, cases, [{**row, "metrics": {"Recall@5": 1}}])
    for broken in (
        [row, row], [], [{**row, "dataset_sample_id": "wrong"}],
        [{**row, "retrieved_docs": ["unknown", *docs[1:]]}],
        [{**row, "retrieved_docs": docs[:-1]}],
        [{**row, "retrieved_docs": [docs[0], *docs[:-1]]}],
    ):
        with pytest.raises(ValueError):
            feeds.align(docs, cases, broken)


def test_only_pinned_public_files_enter_the_input_builder(tmp_path, monkeypatch):
    payload = json.dumps({"id": 0}).encode()
    key = hashlib.sha256(payload).hexdigest()
    monkeypatch.setitem(feeds.SNAPSHOTS, "hotpotqa", ("foo", key))
    path = tmp_path / "hotpotqa.jsonl"
    with pytest.raises(FileNotFoundError):
        feeds.load(tmp_path, "hotpotqa")
    with pytest.raises(ValueError):
        feeds.load(tmp_path, "../unexpected")
    with path.open("xb") as stream:
        stream.write(payload)
    assert feeds.load(tmp_path, "hotpotqa") == [{"id": 0}]
    with path.open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError):
        feeds.load(tmp_path, "hotpotqa", download=True)
