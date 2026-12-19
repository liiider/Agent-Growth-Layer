import pytest

from scripts.value import outcome_review as review


def example(i, goal="older", role="direct", high="a"):
    via = "self" if role == "direct" else "director"
    return {"id": str(i), "goal": [goal], "n": 2, "role": role, "nav": via, "worker": "w1",
            "options": {via + ".min_start": "a", via + ".min_end": high}}


def test_a_verified_answer_eliminates_inconsistent_steps_without_teacher_path():
    first, second, third = [example(i) for i in range(3)]
    next_task = example(6, role="linked", high="b")
    book = review.Book()
    book.add(first, "a")
    assert book.propose(second) is None
    book.add(second, "a")
    assert book.propose(next_task) is None
    assert book.propose(third) in {"self.min_end", "self.min_start"}
    book.add(example(4, high="b"), "a")
    assert book.propose(next_task) == "director.min_start"
    assert book.propose({**next_task, "options": {}}) is None
    book.add(example(5, high="b"), "b")
    assert book.propose(next_task) is None
    with pytest.raises(ValueError):
        book.add(first, "a")


def test_disagreement_missing_or_non_explanatory_feedback_blocks_only_the_affected_scope():
    rows = [example(i, high="b") for i in range(3)]
    book = review.Book()
    for row in rows:
        book.add(row, "a")
    for i in range(3, 5):
        book.add(example(i, goal="death", high="b"), "b")
    assert book.propose(example(5)) == "self.min_start"
    other = example(6, goal="death")
    assert book.propose(other) == "self.min_end"
    book.add(example(7, goal="death"), "no_tool_matches")
    assert book.propose(other) is None
    assert book.propose(example(5)) == "self.min_start"
    missing = {**example(9, role="linked"), "options": {"self.min_start": "a"}}
    assert not review.fields(missing)
    conflict = {**missing, "options": {"director.min_start": "a", "writer.min_start": "b"}}
    assert not review.fields(conflict)


def test_priority_is_label_blind_and_spends_each_review_only_once():
    rows = [example(i, high="b" if i < 2 else "a") for i in range(4)] + [example(9, goal="new")]
    seen = []
    def ask(key):
        assert key not in seen
        seen.append(key)
        return "a"

    picked = review.select(rows, ask, 2, "active", 0)
    assert len(seen) == 2 and set(seen) == {"0", "1"}
    assert [r["id"] for r in picked] == seen
    assert not any("teaching" in r or "answer" in r for r in rows)
    for bad in (rows + rows, [{**rows[0], "answer": "a"}], [{**rows[0], "teaching": "a"}]):
        with pytest.raises(ValueError):
            review.select(bad, ask, 1, "active", 0)
    with pytest.raises(ValueError):
        review.select(rows, ask, 2, "unknown", 0)


def test_whole_and_role_baselines_cannot_use_the_other_teams_private_case():
    for grouping in ("whole", "own"):
        limited = review.Book(grouping)
        for i in (1, 2):
            limited.add(example(i, high="b"), "b")
        assert limited.propose(example(3, high="b")) == "self.min_end"
        assert limited.propose(example(4, role="linked")) is None
