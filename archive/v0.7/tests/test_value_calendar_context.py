"""Check that the resolver binds expressions to the right turn and charges both fallbacks."""

from copy import deepcopy
from datetime import date
from types import SimpleNamespace

import pytest

from benchmark.protocol import hash_value
from scripts.value import calendar_context as ctx

STAMP = "[Recorded 2:30 pm on 8 May, 2023] "
EXAMPLE = {"id": "case", "question": "When was the launch?", "passages": {"H": [
    STAMP + "Lee: launch today and review tomorrow",
    STAMP + "Lee: OK",
    STAMP.replace("8 May", "10 May") + "Lee: review today",
]}}


def example(line, day):
    matches = []
    for word, offset in (("today", 0), ("tomorrow", 1)):
        if word in line:
            matches.append(SimpleNamespace(
                end=line.index(word) + len(word), approximate=False, granularity="day",
                value=f"2023-05-{day.day + offset:02d}",
            ))
    return line + (" (date)" if matches else ""), matches


def capture(item, picked="A"):
    calls = []
    for (key, arm), prompt in ctx.schedule([item]):
        calls.append({"id": key, "arm": arm, "prompt_sha256": hash_value(prompt),
                      "reply": picked if arm == "V" else "unknown", "elapsed_us": 500,
                      "input_tokens": 45, "output_tokens": 1, "finish": "stop"})
    return ctx.grade([item], calls, {"case": ["8 May 2023"]})[0]


def test_changed_external_source_never_runs(tmp_path):
    code = tmp_path / "relative_time.py"
    code.write_text("raise RuntimeError()", encoding="utf8")
    with pytest.raises(ValueError, match="resolver"):
        ctx.load_resolver(code)


@pytest.mark.parametrize(("raw", "value"), [
    ("2023-05-08", "8 May 2023"), ("2023-05", "May 2023"), ("2023", "2023"),
    ("2023-05-08..2023-05-14", "8 May 2023 to 14 May 2023"),
])
def test_preserve_precision(raw, value):
    assert ctx.render_date(raw) == value


def test_same_messages_and_question_without_date_hints_for_event_picker():
    item = ctx.prepare(EXAMPLE, example)
    assert item["values"] == ["8 May 2023", "9 May 2023", "10 May 2023"]
    assert item["passages"]["O"][1] == STAMP + "Lee: OK"
    assert item["passages"]["C"] == item["passages"]["O"][::2]
    prompt = dict(ctx.schedule([item]))["case", "V"][1]["content"]
    assert "today [A] and review tomorrow [B]" in prompt and "today [C]" in prompt
    assert "2023" not in prompt and "(date)" not in prompt
    assert EXAMPLE["question"] in prompt
    assert ctx.render_date(date(2024, 2, 29).isoformat()) == "29 February 2024"


def test_event_picker_pays_for_choice_and_fallback_only_when_needed():
    item = ctx.prepare(EXAMPLE, example)
    row = capture(item)
    result = ctx.route(row, "Q")
    assert result["direct"] and result["exact"] and result["input_tokens"] == 45
    assert result["elapsed_us"] == 500 + item["assembly_us"]
    unsure = capture(item, "X")
    assert ctx.route(unsure, "Q")["input_tokens"] == 90
    assert ctx.route(unsure, "Q")["elapsed_us"] == 1000 + item["assembly_us"]
    assert not ctx.route(unsure, "Q")["direct"]
    assert ctx.route(unsure, "K")["input_tokens"] == 0
    assert ctx.route(unsure, "F")["input_tokens"] == 45
    assert ctx.route(unsure, "C")["input_tokens"] == 45
    with pytest.raises(ValueError, match="letter"):
        capture(item, "E")


def test_agreement_requires_all_dates_to_be_precise_and_identical():
    item = ctx.prepare(EXAMPLE, example)
    item["values"] = ["8 May 2023"] * 3
    assert ctx.route(capture(item), "Q")["input_tokens"] == 0
    item["values"][0] = None
    row = capture(item)
    assert not ctx.route(row, "K")["direct"]
    assert ctx.route(row, "Q")["input_tokens"] == 90
    assert ctx.route(row, "F")["input_tokens"] == 45
    assert ctx.route(capture(item, "B"), "Q")["direct"]


def test_no_hints_share_original_cost_and_cannot_invent_options():
    example_input = deepcopy(EXAMPLE)
    example_input["passages"]["H"] = [STAMP + "Lee: OK"]
    item = ctx.prepare(example_input, example)
    assert [arm for (_, arm), _ in ctx.schedule([item])] == ["O"]
    row = capture(item)
    assert all(ctx.route(row, k)["input_tokens"] == 45 for k in "OCKFVQ")
    ctx.validate(row)
    row["options"] = [None]
    with pytest.raises(ValueError):
        ctx.validate(row)


def test_public_scores_reject_altered_grade_or_choice_cost():
    row = capture(ctx.prepare(EXAMPLE, example))
    ctx.validate(row)
    changed = deepcopy(row)
    changed["options"][0]["exact"] = False
    with pytest.raises(ValueError):
        ctx.validate(changed)
    row["V"]["output_tokens"] = 0
    with pytest.raises(ValueError):
        ctx.validate(row)


def test_per_chat_gain_and_aggregate_cost_include_unsupported_items():
    rows = []
    links = []
    for i in range(160):
        item = ctx.prepare(EXAMPLE, example)
        if i >= 116:
            item["values"] = []
            item["passages"].update(C=[], V=[])
        elif i >= 33:
            item["values"] = item["values"][:1]
            item["passages"]["C"] = item["passages"]["C"][:1]
            item["passages"]["V"] = item["passages"]["V"][:1]
        row = capture(item)
        row["id"] = str(i)
        for k in ctx.order(str(i), bool(row["options"])):
            row[k]["id"] = str(i)
        rows.append(row)
        links.append({"id": str(i), "when": True, "group": i % 8})
    study = {"studies": {"locomo": {"links": links}}}
    payload = {"meta": ctx.META, "study": hash_value(study), "rows": rows}
    scores = ctx.replay(payload, study)
    assert scores["calls"] == 392 and not scores["increment"]
    assert scores["all"]["vs"]["O"]["passed"]
    assert not scores["all"]["vs"]["K"]["passed"]
    assert scores["all"]["arms"]["Q"]["correct_direct"] == 116
    assert scores["all"]["arms"]["Q"]["calls"] == 33 + 44
    assert scores["hits"]["arms"]["Q"]["calls"] == 33
    with pytest.raises(ValueError):
        ctx.replay({**payload, "rows": rows[:-1]}, study)


def test_selector_uses_single_letter_grammar_and_no_prompt_cache():
    from scripts.value.calendar_study import ask

    class Fake:
        def post(self, path, json, timeout):
            assert json["grammar"] == "root ::= [ABCX]"
            assert json["max_tokens"] == 1 and json["cache_prompt"] is False
            return self

        def raise_for_status(self):
            return self

        def json(self):
            return {"choices": [{"message": {"content": "A"}, "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 1}}

    result = ask(Fake(), [{"role": "user", "content": "test"}], 3)
    assert result["reply"] == "A" and result["elapsed_us"] > 0
