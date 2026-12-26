from copy import deepcopy
from itertools import product

import pytest

from research.handoff import kernel as k
from research.handoff import shop


def test_each_active_row_has_two_other_orders_and_cases_do_not_teach():
    for epoch in (1, 2):
        seen = set()
        for topic in shop.topics():
            board = shop.current(topic, epoch)
            table = shop.manual(board)
            verified = shop.confirmations(board)
            for row in board:
                refs = [r for r in verified if r["source"] == row["source"]]
                assert len(refs) == (0 if row["paused"] else 2)
                for r in refs:
                    assert r["id"] not in seen and r["bits"] not in {
                        q["bits"] for q in shop.orders() if q["topic"] == topic
                    }
                    seen.add(r["id"])
                    assert k.ordered(table, r["bits"].__getitem__) == row["source"]
            assert k.fit(board, table, verified)


def test_all_compatible_states_must_agree_before_stopping():
    rows = (k.Rule("one", ("11-",), ()), k.Rule("two", ("---",), ()))
    plan = k.compile_plan(rows, ["10" + str(i % 2) for i in range(12)])
    read = []

    def observe(i):
        read.append(i)
        return "100"[i]

    assert k.decide(plan, observe) == "two"
    assert read == [1]
    for bits in map("".join, product("01", repeat=3)):
        assert k.decide(plan, bits.__getitem__) == k.ordered(rows, bits.__getitem__)


def test_disagreement_and_repeated_ids_do_not_blend_into_policy():
    board = shop.current("A", 1)
    table, verified = shop.manual(board), shop.confirmations(board)
    bad = deepcopy(verified)
    bad[0]["desk"] = "other"
    assert not k.fit(board, table, bad)
    assert not k.fit(board, table, [verified[0], *verified[:-1]])
    assert not k.fit(board, table, verified[1:])


def test_independent_states_and_expected_changes():
    for epoch in (1, 2):
        for q in shop.orders():
            board = shop.current(q["topic"], epoch)
            table = shop.manual(board)
            verified = shop.confirmations(board)
            plan = k.compile_plan(table, [r["bits"] for r in verified])
            source = k.decide(plan, q["bits"].__getitem__)
            assert shop.offer(q, board, verified, source) == shop.expected(q, epoch)
            assert k.ordered(table, q["bits"].__getitem__) == source


def test_invalid_programs_are_inert():
    board = shop.current("A", 1)
    program = shop.read("table")
    assert shop.manual(board) == k.parse(board, program, width=5)
    for raw in (["10"], ["???00"], ["-----", 0], "1----", [], ["0--*0"]):
        with pytest.raises(ValueError):
            k.parse(board, {**program, "A1@1": [raw, []]}, width=5)
