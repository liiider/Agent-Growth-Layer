import pytest

from scripts.value import partial_review as partial


def task(index, outputs=None, answer="a", role="direct"):
    if outputs is None:
        outputs = {"min_start": "a", "min_end": "b"}
    nav = "self" if role == "direct" else "director"
    return {"id": str(index), "n": 2, "goal": ["early"], "role": role, "nav": nav,
            "options": {nav + "." + k: v for k, v in outputs.items()}, "verified": answer,
            "expert": nav + ".min_start"}


def test_no_access_or_missing_evidence_must_never_serve_as_a_positive_or_negative_label():
    proof = partial.Support()
    proof.add(task(1))
    proof.add(task(2, {"min_end": "c"}))
    fresh = task(4, role="linked")
    assert proof.propose(fresh) is None
    proof.add(task(3))
    assert proof.propose(fresh) == "director.min_start"
    assert not proof.propose(task(5, {"min_end": "b"}))
    proof.add(task(6, {"min_end": "a"}))
    assert proof.propose(fresh) == "director.min_start"
    assert proof.propose(task(7, {})) is None
    with pytest.raises(ValueError):
        proof.add(task(3))


def test_a_real_counterexample_blocks_the_shared_step_even_after_many_positive_votes():
    history = [task(i) for i in range(6)]
    bad = task(6, answer="b", role="linked")
    for rows in ([bad, *history], [*history, bad]):
        shared = partial.fit(rows)
        assert not shared.propose(task(7))
        assert not shared.propose(task(8, role="linked"))
        assert partial.fit(rows, "own").propose(task(7)) == "self.min_start"
        assert partial.fit(rows, "count").propose(task(7)) == "self.min_start"
    for scope in ("path", "workflow"):
        assert partial.manual([bad], [task(7)], scope) == ["self.min_start"]
    assert partial.manual([bad], [task(7)], "terminal") == [None]
    assert partial.manual([task(1, {"min_end": "a"})], [task(7)], "terminal") == ["self.min_start"]


def test_multiple_hypotheses_all_need_to_resolve_and_agree():
    history = [task(i, {"min_start": "a", "max_end": "a"}) for i in (1, 2)]
    learned = partial.fit(history)
    assert learned.propose(task(3)) is None
    assert learned.propose(task(4, {"min_start": "b", "max_end": "a"})) is None
    assert learned.propose(task(5, {"min_start": "b", "max_end": "b"}))
    with pytest.raises(ValueError):
        partial.fit(history, "invented")
    with pytest.raises(ValueError):
        partial.manual([], [], "bad")


def test_a_single_failed_check_cannot_be_hidden_by_claiming_fewer_skipped_calls():
    before = {"correct": 55, "loss": 5, "replaced_wrong": 10, "replaced": 30, "f1": .6}
    after = {"correct": 55, "loss": 2, "replaced_wrong": 5, "replaced": 18, "f1": .6}
    assert partial.safe_change(before, after)
    for change in ({"correct": 54}, {"loss": 3}, {"replaced_wrong": 6},
                   {"replaced": 17}, {"f1": .59}):
        assert not partial.safe_change(before, {**after, **change})
