import pytest

from scripts.value import support_sets as proof


def work(i, first, second, choice="a", owner="w1", role="direct"):
    via = "self" if role == "direct" else "director"
    outputs = {"min_start": first, "min_end": second}
    return {"id": str(i), "n": 2, "goal": ["early"], "role": role, "nav": via,
            "options": {via + "." + k: v for k, v in outputs.items() if v is not None},
            "verified": choice, "worker": owner}


def test_remove_only_strict_subsets_keep_a_minority_task_and_remove_a_revoked_exception():
    records = [work(1, "a", "a"), work(2, "a", "a"), work(3, "a", None)]
    q = work(11, "a", None)
    assert proof.fit(records).propose(q) == "self.min_start"
    assert not proof.fit(records[:-1]).propose(q)
    additional = [work(4, None, "a", owner="w2"), work(5, "a", None)]
    assert not proof.fit(records + additional).propose(q)
    assert proof.fit(records + additional, "largest").propose(q) == "self.min_start"
    assert proof.fit(records + additional[1:]).propose(q) == "self.min_start"
    assert proof.fit(records + additional).propose(work(12, "b", "b"))


def test_conflicting_results_are_never_outvoted_and_rebuilding_after_withdrawal_is_exact():
    records = [work(i, "a", None) for i in range(10)]
    q = work(20, "a", "b", role="linked")
    invalid = work(11, "b", None, owner="w2")
    old = proof.fit(records)
    assert old.propose(q) == "director.min_start"
    assert proof.fit(records, "own").propose(q) is None
    for mixed in ([invalid, *records], [*records, invalid]):
        assert not proof.fit(mixed).propose(q)
        fresh = proof.fit([r for r in mixed if r["id"] != invalid["id"]])
        assert fresh.propose(q) == old.propose(q)
    with pytest.raises(ValueError):
        proof.fit(records + records[:1])


def test_reviewed_manual_and_other_rules_cannot_enter_learning_or_create_missing_outputs():
    old = [work(i, "a", None) for i in range(2)]
    query = work(11, "a", None)
    with pytest.raises(ValueError):
        proof.all_choices(old, [query])
    new = {k: v for k, v in query.items() if k not in ("verified", "worker")}
    arms = proof.all_choices(old, [new, {"id": "42"}])
    assert arms["parts"] == ["self.min_start", None]
    assert arms["w2"] == [None, None]
    assert arms["replayed"] == arms["parts"]


def test_check_must_leave_the_task_out_or_the_observed_failure_would_hide_itself():
    consistent = [work(i, "a", None) for i in range(1, 5)]
    bad = work(8, "b", None)
    training = consistent + [bad]
    assert not proof.fit(training).propose(bad)
    assert proof.failed_checks(training) == {"min_start": ["8"]}
    assert not proof.failed_checks(consistent)
    assert not proof.failed_checks(consistent + [work(7, None, "a")])
