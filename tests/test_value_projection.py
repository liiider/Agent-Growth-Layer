import pytest

from scripts.value import projection as view


def materials():
    return ["Alpha\nBooked in 1998 by Rover. Extra Green.",
            "Beta\nRecorded in 2000 by Atlas.", "Rover\nRover (1920–1970) continued in 1999.",
            "Atlas\nAtlas (1911–1994) became a journalist.", "Green\nData 1800."]


def test_relation_is_opened_only_after_planning_and_names_are_masked():
    sources = materials()
    headers = [t.partition("\n")[0] for t in sources]
    seen = []

    def fetch(i):
        seen.append(i)
        return sources[i].partition("\n")[2]

    ticket = view.identify("Which object Alpha or Beta is better?", headers)
    assert ticket and ticket.options == ("Alpha", "Beta") and not seen
    same = view.identify("Which object Atlas or Rover is better?", headers)
    assert same and ticket.workflow == same.workflow
    simple = view.read(ticket, headers, fetch, "own")
    assert simple.signs == {"own.first": "lt"} and seen == [0, 1]
    seen.clear()
    linked = view.read(ticket, headers, fetch, "link")
    assert linked.signs == {"link.first": "gt", "link.second": "lt", "link.difference": "lt"}
    assert set(seen) == {0, 1, 2, 3} and set(linked.opened) == set(seen)
    assert view.identify("Name a location.", headers) is None
    with pytest.raises(ValueError):
        view.read(ticket, headers, fetch, "unsupported")


def example(value, second, result, key="flow"):
    return {"workflow": key, "winner": result,
            "signs": {"own.first": value, "link.first": second}}


def test_prior_only_rule_selects_the_correct_relation_and_does_not_fish_for_more():
    cases = [example("gt", "gt", "right"), example("gt", "lt", "left"),
             example("lt", "lt", "left"), example("lt", "gt", "right")]
    chosen = view.plan(cases, "flow")
    assert chosen.field == "link.first" and chosen.low == "left" and chosen.high == "right"
    assert view.decide(chosen, {"own.first": "lt"}) is None
    assert view.decide(chosen, {"own.first": "gt", "link.first": "lt"}) == "left"
    assert not view.plan(cases, "new").field
    assert view.plan(cases[:1], "flow").field is None
    assert view.plan(cases + [example("gt", "gt", "left")], "flow").field is None


def test_simpler_comparators_see_identical_fields():
    old = [example("lt", "gt", "left"), example("gt", "lt", "right")]
    candidate = {"link.first": "gt", "own.first": "lt"}
    row = view.select(old, "flow", candidate)
    assert row == {"G": "left", "D": "left", "N": "left", "L": "left"}
    assert view.plan(old, "flow").field == "own.first"
    assert not any(view.select(old, "other", candidate).values())


def test_folds_use_disjoint_history_and_same_keys():
    labels = {str(n): "left" for n in range(2, 5)}
    cases = [{"id": str(n), "fold": n, "workflow": "flow",
              "signs": {"own.first": "lt"}} for n in range(5)]
    assert len(view.past(0, cases, labels)) == 3
    assert len(view.past(0, cases, labels, single=True)) == 1
    with pytest.raises(ValueError):
        view.past(0, cases, {**labels, "0": "left"})
