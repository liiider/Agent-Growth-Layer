import json
from io import StringIO

import pytest

from benchmark.protocol import hash_value
from scripts.value import answers
from scripts.value.answer_sources import prompts_for
from scripts.value.local_answers import independently_grade, inspect_calls


def test_independent_grader_requires_token_order_and_counts_repetitions():
    assert independently_grade("An A．B, ７", ["the b seven", "B 7"]) == (2, 2, 2, True)
    assert independently_grade("north west", ["west north"]) == (2, 2, 2, False)
    assert independently_grade("May May 1", ["May 1"]) == (3, 2, 2, False)
    assert independently_grade("Unknown", ["UNKNOWN"]) == (0, 1, 0, False)


def test_local_source_recheck_rejects_answer_or_key_replacement():
    context = prompts_for("Planet?", ["Paris"], {arm: [0] for arm in "RSPT"})
    items = [{"id": hash_value(1), **context}]
    refs = {hash_value(1): ["Mars"]}
    target = StringIO()

    def serve(_):
        return {"reply": "MARS", "input_tokens": 42, "output_tokens": 2,
                "elapsed_us": 33, "finish": "stop"}

    answers.collect(items, serve, target)
    calls = [json.loads(r) for r in target.getvalue().splitlines()]
    archive = answers.grade(items, refs, calls)
    assert inspect_calls(answers.create(items), calls, archive, refs) == 5
    with pytest.raises(ValueError):
        inspect_calls(answers.create(items), calls, archive, {hash_value(1): ["Venus"]})
    calls[2]["reply"] = "Venus"
    with pytest.raises(ValueError):
        inspect_calls(answers.create(items), calls, archive, refs)


@pytest.mark.parametrize("stage", ["answers", "effect", "queue", "adaptive", "cost", "no_calls"])
def test_local_check_uses_the_correct_inputs_and_rejects_an_ambiguous_run(
    tmp_path, capsys, monkeypatch, stage,
):
    from scripts.value import adaptive_answers, costing, effect, local_answers
    from scripts.value.queue_study import NAME

    def save(target, data):
        with target.open("x", encoding="utf8") as stream:
            json.dump(data, stream)

    inputs = tmp_path / "source"
    results = tmp_path / "published"
    private_run = tmp_path / "jobs" / NAME / "one"
    inputs.mkdir()
    results.mkdir()
    private_run.mkdir(parents=True)
    title = "cost" if stage == "no_calls" else stage
    key = hash_value("test")
    refs = {key: ["Uranus", "Mars"]}
    item = {"id": key, "question": "Planet?",
            "passages": {arm: ["Observatory"] for arm in "ARSPTVM"}}
    plan = {"baseline": 5, "candidate": 0 if stage == "no_calls" else 1}
    controls = {"sample": [{"team": True, **dict.fromkeys("BHDLI", 1)}],
                "folds": [0], "plans": [plan]}
    save(inputs / f"{NAME}-inputs.json", [item])
    save(inputs / f"{NAME}-references.json", refs)
    selection = {"answers": "robustness", "cost": "robustness"}.get(title, title)
    locks = {"inputs": hash_value([item]), "references": hash_value(refs)}
    save(results / f"{selection}.json", {"studies": {NAME: locks}, "summary": {NAME: controls}})
    if title == "cost":
        save(results / "budgets.json", {"summary": {NAME: controls}})
        requests = list(costing.schedule([item], controls))
    elif title == "adaptive":
        requests = list(adaptive_answers.schedule([item], controls))
    elif title in ("queue", "effect"):
        requests = list(effect.schedule([item]))
    else:
        requests = list(answers.create([item]))
    rows = []
    if requests:
        with (private_run / "calls.jsonl").open("x", encoding="utf8") as stream:
            for req in requests:
                (identifier, arm), prompt = req
                row = {"id": identifier, "arm": arm, "prompt_sha256": hash_value(prompt),
                       "reply": "The Mars", "input_tokens": 43, "output_tokens": 2,
                       "elapsed_us": 100, "finish": "stop"}
                stream.write(json.dumps(row) + "\n")
                rows.append(answers.mark(req, row, refs))
    filename = f"{NAME}-{title}.json"
    for folder in (private_run, results):
        save(folder / filename, {"rows": rows})
    monkeypatch.setattr(local_answers, "RESULTS", results)
    monkeypatch.setattr("sys.argv", ["check", "--inputs", str(inputs), "--stage", title,
                                     "--source", NAME, "--out", str(tmp_path / "jobs")])
    local_answers.main()
    count = 0 if stage == "no_calls" else 3 if stage in ("effect", "queue") else 5
    assert f"{count} locally recounted" in capsys.readouterr().out
    copy = private_run.parent / "another"
    copy.mkdir()
    save(copy / filename, {"rows": rows})
    with pytest.raises(ValueError, match="one completed run"):
        local_answers.main()


def test_looking_for_reference_text_does_not_change_grades_or_join_separate_passages():
    from scripts.value.local_answers import passage_changes

    passages = [
        (["a red", "red fox", "fox"], ["fox", "the red", "fox"]),
        (["a", "b"], ["b", "a"]),
        (["cat", "cat", "dog"], ["cat", "dog", "dog"]),
        (["no"], ["no"]),
    ]
    items = [{"id": str(i), "passages": {"S": a, "T": b}} for i, (a, b) in enumerate(passages)]
    refs = {"0": ["THE RED FOX"], "1": ["unrelated", "B"], "2": ["No"], "3": ["Yes"]}
    rows = [{"id": str(i), "arm": k, "exact": (i == 1) == (k == "T") and i != 3,
             "overlap": 1, "finish": "length" if i == 0 else "stop"}
            for i in range(len(items)) for k in "ST"]
    trial = passage_changes(items, refs, rows, "S", "T")
    assert trial["count"] == {"content": 2, "order": 1, "same": 1}
    assert trial["gained"]["both"] == 1 and trial["gained"]["order"] == 1
    assert trial["lost"]["before_only"] == 1 and trial["lost"]["boolean"] == 1
    assert trial["lost"]["clipped_output"] == 1
    assert trial["lost"]["overlap"] == 2 and trial["lost"]["content"] == 2
    with pytest.raises(ValueError):
        passage_changes(items, refs, rows[:-1], "S", "T")
    with pytest.raises(ValueError):
        passage_changes(items, refs, rows[::-1], "S", "T")
