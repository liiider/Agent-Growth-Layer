"""Count each independently resolved request once and charge both reading paths."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import votes


def record(side="left", **signs):
    return {"workflow": "a", "signs": signs or {"start": "lt"}, "winner": side}


def test_mirrored_agreement_does_not_count_one_request_twice():
    earlier = [record(), record("right", start="gt"), record("right")]
    assert votes.vote(earlier, {"start": "lt"}, "E") == "left"
    assert votes.vote(earlier, {"start": "gt"}, "R") == "right"
    assert votes.vote(earlier[:1] + earlier[2:], {"start": "lt"}, "E") is None
    assert votes.vote([record(), record("neither")], {"start": "lt"}, "R") is None
    assert votes.vote(earlier, {"end": "lt"}, "R") is None
    assert votes.vote(earlier, {"start": "lt", "end": "gt"}, "E") is None
    assert votes.vote(earlier, {"start": "lt", "end": "gt"}, "R") == "left"
    assert votes.vote([record(start="lt", end="gt")],
                      {"start": "lt", "end": "lt"}, "R") is None


def test_mem0_votes_only_include_exact_returned_relationships_and_keep_counts():
    prior = [record(), record(), record("right"), record("left", start="gt")]
    key = {"start": "lt"}
    assert votes.returned(prior, key, []) is None
    assert votes.returned(prior, key, [hash_value({"start": "gt"})]) is None
    assert votes.returned(prior, key, [hash_value(key)]) == "left"
    assert votes.returned(prior[1:], key, [hash_value(key)]) is None


def test_program_requires_evidence_after_charging_four_per_wrong_choice():
    target = {"start": "gt"}
    assert votes.policy([record()] * 4 + [record("right")], target) is None
    assert votes.policy([record()] * 5 + [record("right")], target) == "right"
    assert votes.policy([], target) is None
    assert votes.policy([record()] * 10, {"start": "eq"}) is None


def test_combination_order_and_fallback_are_paid_only_as_needed():
    row = {"side": {"B": "right", "P": "left", "E": None, "R": "right"},
           "us": {"B": 11, "P": 3, "E": 5, "R": 7}}
    case = {"extract_us": 30, "search_us": 23}
    baseline = {"id": "one", "input_tokens": 499, "output_tokens": 1, "elapsed_us": 1053}
    grades = {"left": {"exact": True}, "right": {"exact": False}}
    pick = votes.apply("V", case, row, grades, baseline)
    assert pick["exact"] and pick["elapsed_us"] == 33 and not pick["input_tokens"]
    mirror = votes.apply("J", case, row, grades, baseline)
    assert not mirror["exact"] and mirror["elapsed_us"] == 37
    assert votes.apply("B", case, row, grades, baseline)["elapsed_us"] == 64
    assert votes.apply("E", case, row, grades, baseline)["elapsed_us"] == 1058
    row["side"]["P"] = None
    assert votes.apply("V", case, row, grades, baseline)["elapsed_us"] == 40
    row["side"]["R"] = None
    assert votes.apply("V", case, row, grades, baseline)["elapsed_us"] == 1063
    assert votes.apply("J", case, row, grades, baseline)["input_tokens"] == 499
    row["side"]["B"] = None
    assert votes.apply("B", case, row, grades, baseline)["elapsed_us"] == 1064


def test_target_outcome_and_other_workflows_do_not_influence_the_current_vote():
    cases = [
        {"id": str(i), "fold": i, "workflow": "a" if i < 4 else "b",
         "signs": {"start": "lt"}, "hits": [hash_value({"start": "lt"})]}
        for i in range(5)
    ]
    grades = {q["id"]: {"winner": "left" if q["fold"] in (2, 3) else "right"} for q in cases}
    selected = votes.derive(cases, grades)
    assert selected["0"]["side"] == dict(B="left", E="left", R="left", P="left")
    assert set(selected["4"]["side"].values()) == {None}
    original = deepcopy(grades)
    grades["0"]["winner"] = "left"
    assert votes.derive(cases, grades)["0"]["side"] == selected["0"]["side"]
    assert votes.derive(cases, original, selected) == selected
    selected["0"]["side"]["E"] = "right"
    with pytest.raises(ValueError):
        votes.derive(cases, original, selected)


def test_wide_path_reuses_original_measured_read_and_charges_additional_vote():
    case = {"probes": {"G": {"elapsed_us": 90}, "N": {"elapsed_us": 130}}}
    chosen = {"side": {"P": None, "E": "left", "R": "right"}, "us": {"E": 3, "R": 6}}
    result = votes.apply("V", case, chosen, {"right": {"exact": True}},
                         {"id": "q", "elapsed_us": 100})
    assert result["direct"] and result["elapsed_us"] == 226
