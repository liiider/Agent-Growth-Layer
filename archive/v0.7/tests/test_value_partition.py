import pytest

from scripts.value import partition as part
from scripts.value.decisions import Row


def case(k, value, role="direct", scope="flow") -> Row:
    return {"id": k, "signs": {"start": value}, "role": role, "workflow": scope}


def test_a_role_still_needs_both_exam_directions_when_other_teachers_exist():
    past = [case(k, v) for k, v in zip("abc", ("lt", "gt", "lt"), strict=True)]
    past.append(case("d", "lt", "linked"))
    tasks = [case("x", "lt", "linked"), case("y", "lt"), case("z", "eq")]
    assert part.possible(past, tasks, True) == set()
    past.append(case("e", "gt", "linked"))
    assert part.possible(past, tasks, True) == {"x", "y"}
    assert part.possible(past, tasks, False) == set()
    past += [case("f", "gt"), case("g", "lt")]
    assert part.possible(past, tasks, False) == {"y"}
    assert part.possible([q for q in past if q["id"] != "e"], tasks, True) == {"y"}


def test_questions_reappear_only_in_other_draws_and_assignments_ignore_grades():
    rows = [{"id": str(i)} for i in range(1000)]
    index = part.folds(rows, 1)
    assert index == part.folds(rows[::-1], 1) and index != part.folds(rows, 2)
    assert all(list(index.values()).count(i) == 200 for i in range(5))
    with pytest.raises(ValueError):
        part.folds(rows[1:] + [rows[2]], 1)


def test_cross_role_test_always_keeps_the_direct_error_count():
    a = {"correct": 100, "wrong": 1}
    assert part.win(a, {"correct": 90, "wrong": 1})
    assert not part.win(a, {"correct": 90, "wrong": 0})
    assert not part.win(a, {"correct": 91, "wrong": 1})
