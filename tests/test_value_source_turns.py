from copy import deepcopy

import pytest

from scripts.value import source_scores as scores
from scripts.value import source_study as study
from scripts.value import source_turns as turns


def fixture():
    return {
        "question_id": "new", "question_type": "multi-session",
        "question": "What is my preferred track?",
        "answer_session_ids": ["answer_a"],
        "haystack_dates": ["2025/10/18", "2025/10/19"],
        "haystack_sessions": [
            [{"role": "assistant", "content": "Pick a preferred track.", "has_answer": False},
             {"role": "user", "content": "My track is Riverside.", "has_answer": True}],
            [{"role": "user", "content": "I liked the track."},
             {"role": "assistant", "content": "The track is by a park."}],
        ],
    }


def test_query_features_never_see_answers_annotations_ids_or_timestamps():
    raw = fixture()
    other = deepcopy(raw)
    other.update(answer="Park", question_id="answer_q", question_type="other",
                 haystack_dates=["a day many years later", "in the future"],
                 haystack_session_ids=["zz", "answer_leak"])
    for session in other["haystack_sessions"]:
        for message in session:
            message.update(has_answer=True)
    old = turns.describe(turns.visible(raw))
    assert old == turns.describe(turns.visible(other))
    assert study.truth(raw) != study.truth(other)
    assert old.fixed["S"][0] in (1, 2)
    assert all(set(x) == set(range(4)) for x in old.fixed.values())


def test_one_component_can_be_hidden_without_removing_the_reference():
    raw = fixture()
    changed = deepcopy(raw)
    changed["haystack_sessions"][0][0]["role"] = "user"
    left = turns.describe(turns.visible(raw))
    right = turns.describe(turns.visible(changed))
    assert left.pool("J") == right.pool("J")
    assert left.pool("L") != right.pool("L")
    assert left.pool("T") != right.pool("T")
    assert left.pool("T") == left.pool("P")
    changed["haystack_sessions"] = [
        [raw["haystack_sessions"][0][0]], raw["haystack_sessions"][0][1:]
        + raw["haystack_sessions"][1],
    ]
    regrouped = turns.describe(turns.visible(changed))
    assert left.pool("L") == regrouped.pool("L")
    assert left.pool("T") != regrouped.pool("T")


def test_exact_turn_not_the_session_scores_and_over_budget_text_is_skipped():
    row = {"gold": [1, 2], "sizes": {"0": 9, "1": 3, "2": 7, "3": 4},
           "orders": {"B": [0, 3, 2, 1]}}
    # Holding the same session or a matching assistant response never earns the missing user mark.
    assert scores.read(row, "B", 1) == (0, 1, 9)
    assert scores.read(row, "B", 5, 11) == (0, 1, 9)
    assert scores.read(row, "B", 10, 16) == (1, 3, 16)
    assert scores.read(row, "B", 10) == (2, 4, 23)
    result = study.record(fixture(), 2)
    assert result["gold"] == [1] and result["user_marks"] == 1
    assert result["fold"] == 2 and result["n"] == 4
    assert "Riverside" not in str(result)


def test_fixed_speaker_preference_preserves_the_same_source_per_session():
    raw = fixture()
    raw["question"] = "What track did you recommend?"
    choices = turns.describe(turns.visible(raw)).fixed
    assert set(choices["S"][:2]) == {1, 2}
    assert set(choices["R"][:2]) == {0, 3}
    assert set(choices["U"][:2]) == {1, 2}
    raw["haystack_sessions"][1][1]["role"] = "unexpected"
    with pytest.raises(ValueError):
        turns.visible(raw)


def test_public_receipts_recompute_with_all_paired_controls_and_detect_tampering():
    rows = []
    for fold in range(5):
        item = study.record(fixture(), fold)
        item["orders"] = {k: [0, 1, 2, 3] for k in scores.ARMS}
        item["sizes"] = {"0": 90, "1": 120, "2": 420, "3": 700}
        rows.append(item)
    report = scores.summarize(rows)
    assert report["n"] == 5 and report["arms"]["L"]["5"]["all"] == 5
    assert report["pairs"]["B"]["gain"] == report["pairs"]["B"]["loss"] == 0
    assert not report["advantage"] and not report["lean"]
    for key, value in (("T", [1, 1, 3, 2]), ("B", [0, 1, 2, 4])):
        changed = deepcopy(rows)
        changed[3]["orders"][key] = value
        with pytest.raises(ValueError):
            scores.summarize(changed)


def test_paired_decisions_use_the_strongest_control_and_real_transmission_cost():
    rows = [study.record(fixture(), i) for i in range(5)]
    for row in rows:
        row.update(n=10, sizes={str(i): 300 for i in range(10)})
        row["orders"] = {k: [0, 2, 3, 4, 5, 1, 6, 7, 8, 9] for k in scores.ARMS}
        row["orders"]["T"] = list(range(10))
    assert scores.summarize(rows)["advantage"]
    assert scores.summarize(rows)["lean"]
    for r in rows:
        r["orders"]["S"] = list(range(10))
        r["sizes"]["9"] = 201
    report = scores.summarize(rows)
    assert not report["advantage"] and not report["lean"]
    assert report["pairs"]["S"]["folds"] == [0] * 5
    assert report["arms"]["T"]["half"]["bytes"] == 7500
    assert report["arms"]["S"]["full"]["bytes"] == 14505


def test_untrusted_session_keys_do_not_replace_charges_for_literal_message_bytes():
    raw = fixture()
    raw["haystack_sessions"][0][1]["content"] = "河边"
    expected = "2025/10/18 user: 河边\n\n".encode()
    assert study._sizes(raw, {"B": [1]}) == {"1": len(expected)}
    raw["haystack_dates"].pop()
    with pytest.raises(ValueError):
        study._sizes(raw, {"B": [1]})
