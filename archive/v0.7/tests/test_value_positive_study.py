from copy import deepcopy

import pytest

from scripts.value import positive as p
from scripts.value import positive_study as evaluate


def example():
    options = ["North", "South"]
    score = evaluate.marks({"options": options, "references": ["North"]})
    q = {
        "id": "i", "extract_us": 5, "search_us": 7,
        "times": dict.fromkeys(p.SHORTCUTS, 2),
        "picks": {"G": "left", "T": None, "L": "right", "N": None, "J": "right", "A": "left"},
        "prompts": {k: k * 64 for k in "FM"},
    }
    records = [
        {"letter": "B" if arm == "M" else "C", "elapsed_us": 100,
         "input_tokens": 99, "output_tokens": 1, "call": i, "prompt_sha256": arm * 64}
        for i, arm in enumerate(p.order("i"))
    ]
    return q, score, records


def test_only_relevant_costs_are_charged_and_original_titles_are_graded():
    q, score, records = example()
    rows = evaluate.paired([q], {"i": score}, records)[0]
    assert not rows["F"]["exact"] and not rows["M"]["exact"]
    assert rows["F"]["elapsed_us"] == 105 and rows["M"]["elapsed_us"] == 112
    assert rows["T"]["elapsed_us"] == 114 and rows["T"]["input_tokens"] == 99
    assert rows["L"]["elapsed_us"] == rows["G"]["elapsed_us"] == 7
    assert not rows["L"]["exact"] and rows["G"]["exact"]
    assert rows["G"]["input_tokens"] == 0 and rows["G"]["direct"]
    assert score["winner"] == "left"
    assert rows["F"]["prediction"] == 0 and rows["M"]["prediction"] == 1
    for key, value in (("letter", "D"), ("output_tokens", 3), ("prompt_sha256", "f")):
        broken = deepcopy(records)
        broken[0][key] = value
        with pytest.raises(ValueError):
            evaluate.paired([q], {"i": score}, broken)


def test_breakthrough_is_predefined_for_all_rows_and_across_folds():
    q, score, records = example()
    rows = evaluate.paired([q], {"i": score}, records)[0]
    ids = [dict(q, fold=i % 5, role="direct") for i in range(100)]
    result = evaluate.compare(ids, [rows] * 100, "M", "G")
    assert result["passed"] and result["stronger"] and result["cheaper"]
    assert not evaluate.compare(ids, [rows] * 100, "A", "G")["passed"]
    assert not evaluate.compare(ids[:5], [rows] * 5, "M", "G")["passed"]
    assert result["gained"] == 100 and result["lost"] == 0


def test_reopen_sorted_prompt_artifact_in_original_recorder_order():
    import json

    from benchmark.protocol import canonical
    from scripts.value.decisions import prompt_hash

    original = p.prompt({"signs": {"start": "lt"}}, "Which is older?", ["一", "二"], [])
    stored = json.loads(canonical(original))
    assert prompt_hash(stored) != prompt_hash(original)
    assert prompt_hash(evaluate.wire(stored)) == prompt_hash(original)
    stored[0]["unapproved"] = "changed"
    with pytest.raises(ValueError):
        evaluate.wire(stored)
