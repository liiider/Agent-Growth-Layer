import pytest

from scripts.value import context_units as units


def test_selection_keeps_titles_speakers_source_order_and_visible_omissions():
    texts = ["Heading\nA name. More words! Last, in 1901.", "Pair\nHome in 2002."]
    result = units.extract("Where in 1901?", texts, article=True)
    assert len(result.pieces) == 4
    assert units.present(result, {3, 0, 2}) == [
        "Heading\nA name. … Last, in 1901.", "Pair\nHome in 2002.",
    ]
    assert units.present(result, {0, 1, 2, 3}) == texts
    assert units.labels(result, ["1901", "Heading"]) == frozenset({0, 2})
    assert not units.labels(result, ["yes"])
    assert units.labels(result, ["pair"]) == frozenset({3})
    assert len(result.documents.features) == 2 and len(result.fragments.features) == 4
    assert len({len(v) for v in result.fragments.features}) == 1
    assert all(isinstance(n, int | float) for v in result.fragments.features for n in v)
    chat = ["user: Hi. More info.\nassistant: Understood.", "李华: 已收到。谢谢。"]
    stream = units.extract("More info?", chat, article=False)
    assert len(stream.pieces) == 4
    assert units.present(stream, {1, 2, 3}) == [
        "user: … More info.\nassistant: Understood.", "李华: 已收到。谢谢。",
    ]
    merged = units.extract("Hi", ["user: Hi. assistant: More info."], article=False)
    assert units.present(merged, {1}) == ["assistant: More info."]
    turns = units.extract("Why?", ["user: Q.\nassistant: A.\nuser: Why?"], False)
    assert units.present(turns, {0, 2}) == ["user: Q.\n…\nuser: Why?"]


def test_charge_in_utf8_stop_at_budget_and_allow_one_explicit_fallback():
    docs = ["日期\n当地时间五月三日。", "Price\n£50. €40. $3.", "Town\n布鲁塞尔。"]
    frame = units.extract("Price?", docs, article=True)
    ordinary = units.score(frame, "H", {}, {})
    target = units.select(frame, ordinary)
    used = len("\n\n".join(target.passages).encode())
    assert not target.fallback and used == target.size <= target.budget
    assert target.budget == 42 * len("\n\n".join(docs).encode()) // 100
    assert units.present(frame, set(target.indices)) == target.passages
    single = units.extract("Large?", ["Long\n" + "x" * 100], article=True)
    plan = units.select(single, (1.0,))
    assert plan.fallback and plan.size > plan.budget and plan.indices == (0,)
    assert plan.passages == ["Long\n" + "x" * 100]


def test_fixed_policy_cannot_read_fit_and_unused_outcomes_do_not_change_a_choice():
    frame = units.extract("When did Bob sing?", ["A\nBob sang.", "B\nHe then left."], True)
    a, b = {0: 1000, 1: 0}, {0: 0, 1: 1000}
    assert units.score(frame, "H", a, b) == units.score(frame, "H", b, a)
    assert units.score(frame, "W", a, a) == units.score(frame, "W", a, b)
    assert units.score(frame, "E", b, a) == units.score(frame, "E", a, a)
    assert units.score(frame, "C", a, a) != units.score(frame, "C", b, b)
    assert units.score(frame, "W", b, a)[1] > units.score(frame, "W", b, a)[0]
    with pytest.raises(ValueError):
        units.score(frame, "W", {}, b)
    with pytest.raises(ValueError):
        units.select(frame, (1.0,))
    with pytest.raises(ValueError):
        units.extract("test", [], False)
