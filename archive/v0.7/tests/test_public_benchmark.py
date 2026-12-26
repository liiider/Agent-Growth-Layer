import hashlib
import io
import json
from pathlib import Path

import pytest

from benchmark.datasets import SOURCES, batches, verify
from benchmark.retrieval import evaluate, search


def write(root: Path, name: str, rows: list) -> None:
    (root / f"{name}.json").write_text(json.dumps(rows), encoding="utf8")


@pytest.mark.parametrize("name,paragraph", [("hotpotqa", "ab"), ("2wikimultihopqa", "a b")])
def test_full_corpus_and_exact_supporting_text(tmp_path, name, paragraph):
    write(tmp_path, name + "_corpus", [
        {"title": "same", "text": "decoy"}, {"title": "same", "text": paragraph}
    ])
    write(tmp_path, name, [{
        "_id": "q", "context": [["same", ["a", "b"]]], "supporting_facts": [["same", 0]],
        "question": "same", "answer": "secret", "type": "bridge",
    }])
    docs, cases = next(batches(tmp_path, name))
    assert len(docs) == 2
    assert cases[0].gold == {1}
    assert "secret" not in str(docs)


def test_musique_uses_support_flag(tmp_path):
    write(tmp_path, "musique_corpus", [{"title": "A", "text": "x"}])
    write(tmp_path, "musique", [{
        "id": "q", "question": "x", "paragraphs": [
            {"title": "A", "paragraph_text": "x", "is_supporting": True},
            {"title": "B", "paragraph_text": "y", "is_supporting": False},
        ]
    }])
    assert next(batches(tmp_path, "musique"))[1][0].gold == {0}


def test_locomo_keeps_conversations_separate_and_accounts_for_skips(tmp_path):
    write(tmp_path, "locomo10", [{
        "sample_id": name,
        "conversation": {"session_1": [{"dia_id": "D1:1", "speaker": "A", "text": name}]},
        "qa": [
            {"question": "first", "category": 4, "evidence": ["D1:1"]},
            {"question": "bad", "category": 1, "evidence": ["D1:1", "D1:9"]},
            {"question": "unknown", "category": 3, "evidence": []},
            {"question": "trap", "category": 5, "evidence": ["D1:1"]},
        ],
    } for name in ("first", "second")])
    result = evaluate(batches(tmp_path, "locomo"), limit=None)
    assert result["scored"] == 2
    assert result["recall@5"] == 0.5
    assert result["by_category"]["4"]["scored"] == 2
    assert result["skipped"] == {"adversarial": 2, "no_evidence": 2, "invalid_evidence": 2}
    assert len(result["cases"]) == 8
    assert evaluate(batches(tmp_path, "locomo"), limit=1)["scored"] == 1


def test_longmemeval_masks_labels_and_excludes_abstention(tmp_path):
    row = {
        "question": "alpha beta", "question_type": "multi-session",
        "haystack_sessions": [[{"role": "user", "content": word, "has_answer": True}]
                              for word in ("alpha", "gamma")],
        "haystack_session_ids": ["answer_a", "answer_b"],
        "answer_session_ids": ["answer_a", "answer_b"], "answer": "hidden",
    }
    write(tmp_path, "longmemeval_s_cleaned", [dict(row, question_id=i) for i in ("q", "q_abs")])
    groups = list(batches(tmp_path, "longmemeval"))
    assert groups[0][0] == ["user: alpha", "user: gamma"]
    result = evaluate(groups, limit=None)
    assert result["skipped"] == {"abstention": 1}
    assert result["recall@5"] == 0.5
    assert result["all@5"] == 0
    assert "hidden" not in str(result)


def test_fts_operators_are_literal_terms():
    assert search(["red", "blue"], ['red " OR (*)', "!!!"]) == [[0], []]


def test_tampering_rejected_before_scoring(tmp_path):
    write(tmp_path, "locomo10", [])
    with pytest.raises(ValueError, match="SHA-256"):
        verify(tmp_path, "locomo")


def test_fetch_only_missing_and_verified_bytes(tmp_path, monkeypatch):
    data = b"[]"
    filename = "locomo10.json"
    digest = hashlib.sha256(data).hexdigest()
    source = {**SOURCES[filename], "size": len(data), "sha256": digest}
    monkeypatch.setitem(SOURCES, filename, source)
    replies = iter([b"bad", data])
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: io.BytesIO(next(replies)))
    with pytest.raises(ValueError, match="SHA-256"):
        verify(tmp_path, "locomo", download=True)
    assert not (tmp_path / filename).exists()
    for _ in range(2):
        assert verify(tmp_path, "locomo", download=True) == {filename: digest}


def test_custom_retriever_only_receives_text_and_must_return_distinct_ids(tmp_path):
    write(tmp_path, "locomo10", [{
        "sample_id": "q",
        "conversation": {"session_1": [{"dia_id": "D1:1", "speaker": "A", "text": "hi"}]},
        "qa": [{"question": "hello?", "category": 1, "evidence": ["D1:1"]}],
    }])

    def retrieve(docs, queries):
        assert docs == ["A: hi"]
        assert queries == ["hello?"]
        return [[0, 0]]

    with pytest.raises(ValueError, match="Invalid document"):
        evaluate(batches(tmp_path, "locomo"), limit=None, retrieve=retrieve)
