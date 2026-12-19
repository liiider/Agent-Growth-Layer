import pytest

from scripts.value import projection as p
from scripts.value import routes as r


def observation(words, first="lt", other="gt", winner="left"):
    return r.Example(frozenset(words.split()), {"own.first": first, "link.first": other}, winner)


def test_transfers_an_operation_to_a_new_pair_and_reads_only_that_operation():
    records = [observation("later owner"), observation("later owner", "gt", "lt", "right"),
               observation("earlier owner", "lt", "gt", "right"),
               observation("earlier owner", "gt", "lt", "left")] * 2
    rule = r.fit(records)
    assert rule.net == 7 and rule.errors == 0 and rule.splits == 1
    assert rule.select(frozenset(("later", "owner", "new"))) == p.Plan("own.first", "left", "right")
    chosen = rule.select(frozenset(("earlier", "owner", "new")))
    assert p.decide(chosen, {"link.first": "lt"}) is None
    assert p.decide(chosen, {"own.first": "gt"}) == "left"


def test_depth_search_recovers_an_interaction_with_no_greedy_gain():
    cases = [observation("a b"), observation("a c", winner="right"),
             observation("d b", winner="right"), observation("d c")] * 4
    shallow = r.fit(cases, depth=1)
    assert not shallow.operation.field
    full = r.fit(cases, depth=2)
    assert (full.net, full.errors, full.splits) == (13, 0, 3)
    for x in cases:
        assert p.decide(full.select(x.terms), x.signs) == x.winner
    assert r.fit(list(reversed(cases))) == full


def test_incomplete_and_inconsistent_outcomes_can_cause_referral():
    x = observation("sample")
    assert not r.fit([]).operation.field
    assert not r.fit([x]).operation.field
    assert not r.fit([x, x, observation("sample", winner="neither")]).operation.field
    assert not r.fit([observation("all", "eq", "eq")] * 10).operation.field
    assert r.fit([x], symmetric=False).operation == p.Plan("own.first", "left", None)
    y = observation("sample", "gt", "lt", "left")
    assert not r.fit([x, y] * 3).operation.field
    assert r.fit([x, y] * 3, symmetric=False).operation == p.Plan("own.first", "left", "left")
    with pytest.raises(ValueError):
        r.fit([observation("empty", winner="unverified")])
    with pytest.raises(ValueError):
        r.fit([x], depth=5)


def test_equal_overlap_uses_all_tied_workflows_and_cannot_guess_on_conflicts():
    rows = [observation("a b"), observation("a c", winner="right"), observation("d")]
    assert r.closest(rows, frozenset({"a"})) == rows[:2]
    assert r.closest(rows, frozenset({"z"})) == []
    assert r.nearby(rows, frozenset({"a"}), rows[0].signs) is None
    assert r.nearby(rows, frozenset({"a", "c"}), {"own.first": "gt"}) == "left"
    assert r.borrow(rows, frozenset({"a"})) == p.Plan()
    assert r.borrow([rows[0]] * 2, frozenset({"a"})) == p.Plan("own.first", "left", "right")


def test_new_signatures_stay_together_even_when_the_word_order_changes():
    sets = [frozenset("ab"), frozenset("ba"), *[frozenset(t) for t in "cdefg"]]
    groups = r.assign(sets)
    assert groups[0] == groups[1] and set(groups) == set(range(5))
    assert r.assign(sets[::-1]) == groups[::-1]
    with pytest.raises(ValueError):
        r.assign(sets + [frozenset()])
