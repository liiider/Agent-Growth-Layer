import json
from contextlib import nullcontext
from copy import deepcopy
from datetime import date

import pytest

from benchmark.protocol import hash_value
from scripts.value import local_answers, time_answers, time_study
from scripts.value.answers import INSTRUCTION
from scripts.value.decisions import Row
from scripts.value.time_study import ARMS, RESERVED, calendar_day, decorate


@pytest.mark.parametrize("raw", [
    "29 Feb, 2024", "  February 29, 2024. ", "2024-02-29", "29 FEBRUARY 2024", "Feb. 29 2024",
])
def test_only_unambiguous_calendar_dates_are_equivalent(raw):
    assert calendar_day(raw) == date(2024, 2, 29)


@pytest.mark.parametrize("raw", [
    "29 Feb 2023", "April 31, 2020", "2/3/2020", "March 2020", "2020",
    "June 2014 or later", "2000-1-2", "Dec 2021 2", "Nov 2020 20", "00 Jan 2022",
    "yesterday", "10am on 4 Dec 2020", "March 5 2020 at noon", "2020-12-12 and 2020-12-13",
])
def test_never_invent_a_day_or_guess_an_ambiguous_format(raw):
    assert calendar_day(raw) is None


def test_stamps_bind_by_position_even_for_repeated_messages_and_shift_only_the_control():
    msg = {"speaker": "Alex", "text": "Yesterday. Today! Tomorrow?"}
    conv = {"session_2_date_time": "1:33 pm on 1 March, 2024", "session_2": [msg],
            "session_5": [msg], "session_5_date_time": "11:40 am on 31 December, 2020"}
    text = "Alex: " + msg["text"]
    stamps = time_study.bind(conv, [text, text])
    first, last = stamps
    assert first != last and "2024" in first and "2020" in last
    assert decorate(first, text, "T") == text
    assert decorate(first, text, "R") == decorate(first, text, "H")
    assert "29 February 2024" not in decorate(first, text, "H")
    assert "29 February 2024" in decorate(first, text, "D")
    assert "7 March 2024" in decorate(first, text, "W")
    assert "1 January 2021" in decorate(last, text, "P")
    assert "30 December 2020" in decorate(last, text, "S")
    assert "yesterday =" not in decorate(first, "Alex: Yesterdayland", "D")
    assert all(decorate(first, text, k).endswith(text) for k in ARMS)
    with pytest.raises(ValueError):
        time_study.bind(conv, [text])
    with pytest.raises(ValueError):
        time_study.bind(conv, ["bad", text])
    with pytest.raises(ValueError):
        time_study.bind({**conv, "session_5_date_time": ""}, [text, text])
    with pytest.raises(ValueError):
        decorate("1:50 pm on 30 February, 2021", text, "D")


def test_time_scope_is_decided_without_answers_or_target_evidence():
    assert RESERVED == {9, 6}
    rows = [{"id": f"{i:064x}", "group": i % 10, "question": hash_value(i),
             "when": i % 3 != 0} for i in range(750)]
    previous = [{"id": v["id"], "index": i} for i, v in enumerate(rows[:200])]
    rows[200]["question"] = rows[0]["question"]
    rows[214]["question"] = rows[211]["question"]
    eligible = time_study.choose(rows, previous)
    assert len(eligible) == 240
    assert sum(t["when"] for t in eligible) == 160
    assert not {v["group"] for v in eligible}.intersection(RESERVED)
    assert not {200, 214}.intersection(v["index"] for v in eligible)
    with pytest.raises(ValueError):
        time_study.choose(rows, previous[1:])
    with pytest.raises(ValueError):
        time_study.choose(rows[:250], previous)
    with pytest.raises(ValueError):
        time_study.choose([*rows, rows[-1]], previous)


def input_item(i):
    return {"id": str(i), "question": "When?", "passages": {k: ["one"] for k in ARMS},
            "clipped": dict.fromkeys(ARMS, 0)}


def test_graded_calls_preserve_strict_and_date_equivalent_changes_and_all_dialogues():
    items = [input_item(i) for i in range(16)]
    ids = [x for x in range(10) if x not in RESERVED]
    links = [{"id": str(i), "group": ids[i % 8], "when": i < 8, "index": i} for i in range(16)]
    refs = {str(i): ["1 March 2024"] for i in range(len(items))}
    calls = []
    for (key, arm), prompt in time_answers.schedule(items):
        assert prompt[0]["content"].startswith(INSTRUCTION)
        assert (prompt[0]["content"] == INSTRUCTION) is (arm in "TR")
        assert "March" not in prompt[1]["content"]
        reply = "UNKNOWN" if arm == "W" else "March 1, 2024" if arm == "H" else "1 March 2024"
        calls.append({"arm": arm, "id": key, "prompt_sha256": hash_value(prompt),
                      "reply": reply, "input_tokens": 80, "output_tokens": 5,
                      "elapsed_us": 765, "finish": "stop"})
    rows = time_answers.grade(items, calls, refs)
    assert len(rows) == 112 and "reply" not in rows[0]
    stats = time_answers.measure(rows, links)
    assert stats["when"]["arms"]["H"]["exact"] == 0
    assert stats["when"]["arms"]["H"]["date_exact"] == 8
    assert stats["when"]["vs"]["H"]["net"] == [1] * 8
    assert not stats["procedure"] and not stats["team"] and stats["ordinary"]
    assert stats["routed"]["exact"] == 16
    for changed in (rows[:-1], rows[::-1], [*rows, rows[0]]):
        with pytest.raises(ValueError):
            time_answers.measure(changed, links)
    bad = deepcopy(rows)
    bad[0]["day_reference"] = None
    with pytest.raises(ValueError):
        time_answers.measure(bad, links)
    with pytest.raises(ValueError):
        time_answers.grade(items, calls[::-1], refs)


def test_qualification_rejects_format_only_and_one_conversation_improvements():
    report: Row = {
        "arms": {k: {"em": .42, "f1": .55, "date_exact": 75} for k in ARMS},
        "vs": {k: {"wins": 5, "double_harm": 0} for k in ARMS},
    }
    report["arms"]["D"] = {"em": .52, "f1": .58, "date_exact": 76}
    assert time_answers.qualifies(report)
    for group, arm, field, number in (
        ("vs", "H", "wins", 4), ("vs", "R", "double_harm", -1),
        ("arms", "D", "date_exact", 75), ("arms", "D", "f1", .57),
        ("arms", "T", "em", .43), ("arms", "W", "em", .50),
    ):
        changed = deepcopy(report)
        changed[group][arm][field] = number
        assert not time_answers.qualifies(changed)


def test_local_recount_compares_calendar_digest_with_the_originals(tmp_path, monkeypatch):
    published = tmp_path / "posted"
    published.mkdir()
    items = [input_item(i) for i in range(2)]
    links = [{"id": str(i), "group": 1, "when": i == 0} for i in range(2)]
    gold = {str(i): ["2 June 2022"] for i in range(2)}
    for name, value in (("inputs", items), ("references", gold)):
        time_study.save(tmp_path / f"locomo-{name}.json", value)
    lock = {"links": links, "inputs": hash_value(items), "references": hash_value(gold)}
    plan = {"studies": {"locomo": lock}}
    time_study.save(published / "time.json", plan)
    monkeypatch.setattr(time_answers, "recipient", lambda *args: nullcontext())
    monkeypatch.setattr("scripts.value.answers.complete", lambda *args: {
        "reply": "Jun 2, 2022", "input_tokens": 55, "output_tokens": 4, "elapsed_us": 12,
        "finish": "stop",
    })
    time_answers.run(tmp_path, tmp_path / "jobs", tmp_path, tmp_path, plan)
    capture, = (tmp_path / "jobs" / "locomo").iterdir()
    name = "locomo-time.json"
    trial = json.loads((capture / name).read_bytes())
    assert trial["summary"]["when"]["arms"]["T"]["date_exact"] == 1
    time_study.save(published / name, trial)
    monkeypatch.setattr(local_answers, "RESULTS", published)
    assert local_answers.inspect_source("locomo", "time", tmp_path, capture) == 14
    trial["rows"][1]["day_prediction"] = None
    copies = tmp_path / "wrong"
    copies.mkdir()
    time_study.save(copies / name, trial)
    time_study.save(copies / "time.json", plan)
    (copies / "calls.jsonl").write_bytes((capture / "calls.jsonl").read_bytes())
    monkeypatch.setattr(local_answers, "RESULTS", copies)
    with pytest.raises(ValueError, match="calendar day"):
        local_answers.inspect_source("locomo", "time", tmp_path, copies)
