from copy import deepcopy

import pytest

from scripts.value import context_study as study
from scripts.value.context_units import extract


def test_question_order_excludes_scheduled_time_questions():
    keys = [f"{i:064x}" for i in reversed(range(1000))]
    assert study.choose("locomo", keys, set(keys[-260:])) == sorted(keys)[260:360]
    assert study.choose("hotpotqa", keys, set()) == sorted(keys)[200:300]
    assert study.choose("2wikimultihopqa", keys, set()) == sorted(keys)[800:900]
    assert study.choose("musique", keys, set()) == sorted(keys)[300:400]
    with pytest.raises(ValueError):
        study.choose("unknown", keys, set())
    with pytest.raises(ValueError):
        study.choose("hotpotqa", keys * 2, set())


def sample(index, fold):
    question = "What changed?"
    texts = ["A\nChanged last year. Or not.", "B\nSecond statement.", "C\nThird."]
    return study.Input(f"{index:064x}", index, fold, question, extract(question, texts, True),
                       list(reversed(texts)))


def test_learner_cannot_observe_recipient_outcomes_or_evidence(monkeypatch):
    history = [sample(i, i) for i in (2, 3, 4)]
    targets = [sample(5, 0)]
    labels = {q.key: (["last year"], frozenset({1})) for q in history}
    seen = []

    def mock(train, pools, *, scores_out):
        assert all(q.fold not in (0, 1) for q in train)
        assert all(not hasattr(p, "gold") for p in pools)
        seen.append(train[0].gold)
        scores_out.extend({n: n + 1 for n in p.ids} for p in pools)
        return [], {"artifact": "a" * 64}

    monkeypatch.setattr(study, "learn", mock)
    result, audit = study.fit(0, history, targets, labels)
    assert seen == [frozenset({0}), frozenset({1})]
    assert len(result) == 1 and audit["n"] == 3
    unsafe = {**labels, targets[0].key: (["Third"], frozenset({2}))}
    with pytest.raises(ValueError):
        study.fit(0, history, targets, unsafe)
    with pytest.raises(ValueError):
        study.fit(0, [*history, *targets], targets, unsafe)


def test_raw_prompt_binding_and_span_accounting():
    sample_row = sample(7, 1)
    packed, line = study.build(sample_row, ({i: i for i in range(4)}, {i: i for i in range(3)}))
    study.verify_item("musique", line, packed)
    assert packed["passages"]["B"] == sample_row.frame.texts
    assert packed["passages"]["P"] == sample_row.frame.texts[:2]
    assert packed["passages"]["S"] == sample_row.local
    assert set(line["cut"]) == set("HWEC")
    altered = deepcopy(packed)
    altered["passages"]["W"][0] += "extra"
    with pytest.raises(ValueError):
        study.verify_item("musique", line, altered)
    bad = deepcopy(line)
    bad["cut"]["W"]["indices"] = []
    with pytest.raises(ValueError):
        study.verify_item("musique", bad)
