import json

import pytest

from research.handoff import blind, packets, shop


def test_writer_only_receives_new_policy_and_readers_do_not_see_expected(monkeypatch):
    read = shop.read

    def restricted(name):
        assert name not in {"table", "expected"}
        return read(name)

    monkeypatch.setattr(shop, "read", restricted)
    before, change = (packets.writer(e) for e in (1, 2))
    assert "C3@1" in before and "C3@2" not in before
    assert "C3@2" in change and "C3@1" not in change and "A1@1" not in change
    assert all(r["desk"] not in before + change for r in read("receipts"))
    for order in shop.orders():
        texts = []
        for e in (1, 2):
            texts.append(packets.reader(order, e, "N", []))
            cards = packets.documents(order["topic"], e)
            assert len(cards) == 5
            index = packets.reader(order, e, "I", [])
            assert all(card not in texts[-1] and card in index for card in cards.values())
            assert order["id"] not in index
            with pytest.raises(ValueError):
                packets.reader(order, e, "M", ["A9@3"])
        assert texts[0] == texts[1]


def test_reject_tool_events_missing_usage_retries_and_extra_answers():
    events = [
        {"type": "thread.started", "thread_id": "isolated"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "wrong"}},
        {"type": "turn.completed",
         "usage": {"input_tokens": 9, "cached_input_tokens": 3, "output_tokens": 2}},
    ]

    def decode(rows):
        return blind.capture(b"\n".join(json.dumps(r).encode() for r in rows))

    assert decode(events)["answer"] == "wrong"
    tool = {"type": "item.started", "item": {"type": "command_execution"}}
    for bad in (events[:-1], [*events[:2], tool, *events[2:]], [*events[:3], *events[2:]],
                [*events[:3], {"type": "error"}, events[-1]], events * 2):
        with pytest.raises(ValueError):
            decode(bad)
