from dataclasses import replace

import pytest

from benchmark.calibration import ORDERS
from scripts.value.preference import Observation, compare, evaluate, rank, vote


def observations(name, winners):
    rows = []
    for i in range(2):
        for order in ORDERS:
            correct = "yes" if i == 0 else "no"
            choices = {k: (correct if winners[k] else ("no" if i == 0 else "yes")) for k in "CDF"}
            rows.append(Observation((name, i, order), correct, "no", i == 0, choices,
                                    {"C": 80, "D": 100, "F": 90}))
    return rows


def test_stability_precedes_raw_correct_ties_prefer_literal_and_vote_handles_abstentions():
    tied = observations("a", dict.fromkeys("CDF", True))
    assert rank(tied) == "C"
    changed = [replace(v, choices={**v.choices, "C": "defer"}) if i in (0, 6)
               else v for i, v in enumerate(tied)]
    for i in (6, 7, 8):
        changed[i] = replace(changed[i], choices={"C": changed[i].choices["C"],
                                                  "D": "wrong", "F": "wrong"})
    assert rank(changed) == "D"
    assert vote({"C": "a", "D": "b", "F": "defer"}) == "a"
    assert vote({"C": "a", "D": "defer", "F": "defer"}) == "defer"
    with pytest.raises(ValueError):
        rank(changed[1:])


def test_menu_scramble_does_not_change_preference_and_delivery_labels_cannot_train_it():
    early = observations("a", {"C": False, "D": True, "F": False})
    early += observations("b", {"C": True, "D": False, "F": False})
    late = [replace(r, key=(r.key[0], r.key[1] + 2, r.key[2])) for r in early]
    report = evaluate(early, late)
    assert report["chosen"] == {"a": "D", "b": "C"}
    assert report["external"] == {"a": "C", "b": "D"}
    assert report["arms"]["choice"]["correct"] == 24
    assert report["arms"]["choice"]["stable_rules"] == 2
    assert report["arms"]["vote"]["input_tokens"] == report["training_tokens"] == 6480
    assert report["signal"]
    assert compare(late, report["chosen"], report["external"]) == {"gained": 0, "lost": 24}
    flipped = [replace(r, choices={**r.choices, "C": r.gold, "D": "defer"}) for r in late]
    assert evaluate(early[::-1], flipped)["chosen"] == report["chosen"]
    assert not evaluate(early, flipped)["signal"]
    with pytest.raises(ValueError):
        evaluate(early, early)
    with pytest.raises(ValueError):
        evaluate(early, late + [late[-1]])


def test_single_observation_weights_all_36_historical_pairs_without_target_labels():
    from scripts.value.single import one_round

    old = observations("a", {"C": False, "D": True, "F": False})
    future = [replace(r, key=(r.key[0], r.key[1] + 2, r.key[2])) for r in old]
    for i in (0, 1, 2, 6, 7, 8):
        old[i] = replace(old[i], choices={**old[i].choices, "C": old[i].gold})
    result = one_round(old, future)
    assert result["selection"]["a"] == {"C": 9, "D": 27, "F": 0}
    assert result["correct"] == result["gained"] == 9
    assert result["lost"] == 0 and result["exception"] == 4.5
    assert result["input_tokens"] == 1140 and result["training_tokens"] == 540
    assert result["by_mix"] == {"10": 75.0, "50": 75.0, "90": 75.0}
    assert not result["signal"]
    changed = [replace(r, choices={"C": r.gold, "D": "defer", "F": "defer"}) for r in future]
    reverse = one_round(old[::-1], changed)
    assert reverse["correct"] == 3 and reverse["lost"] == 9
    assert reverse["selection"] == result["selection"]
    with pytest.raises(ValueError):
        one_round(old, old)
    with pytest.raises(ValueError):
        one_round(old, future[:-1])


def test_single_observation_prioritizes_correct_exception_then_avoids_original_error():
    from scripts.value.single import one_round

    early = observations("a", {"C": True, "D": False, "F": False})
    future = [replace(r, key=(r.key[0], r.key[1] + 2, r.key[2])) for r in early]
    for i, item in enumerate(early):
        picks = {"C": "yes", "D": "no", "F": "defer" if item.applies else "no"}
        early[i] = replace(item, choices=picks)
    trial = one_round(early, future)
    assert trial["selection"]["a"]["F"] == 36
    assert trial["gained"] == 0 and trial["lost"] == 12
