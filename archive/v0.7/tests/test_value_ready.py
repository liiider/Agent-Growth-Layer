from scripts.value import ready
from scripts.value import work_results as work


def offer(triple, remaining):
    pair = [(remaining[0],), (remaining[1],)]
    return work.Offer(tuple(triple), {"start": {"direct": pair}})


def test_ready_first_keeps_order_and_does_not_optimize_future_checks():
    original = offer("abc", "de")
    first = offer("ade", "bc")
    second = offer("adf", "eg")
    plan = work.Plan(original, [original, first, second], {}, ("direct",))
    assert ready.ready_first(plan, set()).original is original
    known = set("adefg")
    updated = ready.ready_first(plan, known)
    assert updated.original is first and plan.original is original
    assert first.cost(known) == 2 and second.cost(known) == 0


def test_saving_requires_the_same_individual_actions_and_no_added_errors():
    before = dict(paid=8)
    after = dict(paid=6)
    score = dict(trace="one", wrong=0, unsupported=0)
    assert ready.saved(before, after, score, score)
    assert not ready.saved(before, dict(paid=7), score, score)
    assert not ready.saved(dict(paid=0), dict(paid=0), score, score)
    for changed in (dict(trace="two"), dict(wrong=1), dict(unsupported=1)):
        assert not ready.saved(before, after, score, score | changed)
