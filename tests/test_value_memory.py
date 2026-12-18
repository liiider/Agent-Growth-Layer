from copy import deepcopy

import pytest

from scripts.value.decisions import archived, controls, evaluate, public
from scripts.value.memory import corpus, lookup, verify, word_match


class FakeMemory:
    def __init__(self):
        self.db = {}

    def add(self, scope, text):
        self.db.setdefault(scope, []).append(text)

    def search(self, scope, task):
        return self.db[scope][0]


def test_archive_and_retrieval_checks_are_independent_of_answer_labels():
    cases = public()
    memory = FakeMemory()
    records = lookup(cases, memory)
    assert len(memory.db) == 13 and len(memory.db["shared"]) == 12
    assert set(memory.db["shared"]) == set(corpus(cases).values())
    result = verify(cases, records)
    assert result["single"]["hit"] == 48
    assert result["joint"]["hit"] == 4
    assert word_match("冷藏物品", {"a": "申请修改发票", "b": "冷藏运输"}) == "b"
    assert word_match("X", {"a": "无关"}) is None
    edited = deepcopy(records)
    edited["rows"][0]["id"] = "unexpected"
    with pytest.raises(ValueError):
        verify(cases, edited)
    with pytest.raises(ValueError):
        verify(cases, {**records, "rows": records["rows"][:-1]})


@pytest.mark.parametrize("model, true_pairs", [("qwen", 20), ("gemma", 12)])
def test_recover_old_public_decisions_and_reject_changed_letter(model, true_pairs):
    raw = archived(model)
    cases = public()
    old = controls(cases, raw)
    assert evaluate(cases, old["E"])["both"] == true_pairs
    raw["trace"][0]["answers"]["012"]["S"]["prompt_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        controls(cases, raw)
