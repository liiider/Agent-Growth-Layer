from copy import deepcopy

from research.handoff import desk, shop


def test_state_requires_live_role_current_source_and_signed_queue():
    q = shop.orders()[0]
    before = shop.expected(q, 1)
    with desk.Case(q) as d:
        wrong = "sign" if before["tool"] == "open" else "open"
        assert d.submit(1, {**before, "tool": wrong}) is None
        assert d.submit(1, {**before, "desk": "unknown"}) is None
        assert d.submit(1, before) == before
        assert d.submit(1, before) is None


def test_superseded_by_priority_even_though_original_source_is_still_active():
    q = next(r for r in shop.orders() if shop.expected(r, 1)["source"] == "A3@1")
    old = shop.expected(q, 1)
    current = desk.prepare(2, "D", shop.read("table"))
    with desk.Case(q) as d:
        assert desk.binding(q, 2, old)
        assert d.resume(old, current) is None


def test_old_receipt_replay_is_scoped_and_does_not_charge_twice_for_a_field():
    next_policy = desk.prepare(2, "D", shop.read("table"))
    old_policy = desk.prepare(1, "D", shop.read("table"))
    for q in shop.orders():
        with desk.Case(q) as d:
            past = d.suggest(old_policy)
            memory = deepcopy(d.reads)
            assert past == shop.expected(q, 1)
            expected = shop.expected(q, 2)
            assert d.resume(past, next_policy) == (past if past == expected else None)
            assert memory.items() <= d.reads.items()
            assert d.lookups == len(d.reads)


def test_parser_never_grants_an_operation_for_invalid_or_duplicate_fields():
    assert desk.decode("invalid") == {}
    assert desk.decode('{"x": 1, "x": 2}') == {}
    assert desk.decode("[]") == {}
    assert desk.decode('{"ok":true}') == {"ok": True}
    assert not desk.prepare(1, "W", {})
