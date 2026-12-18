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
