import io
import json
from copy import deepcopy

import pytest

from scripts.value import answers
from scripts.value import context_answers as trial
from scripts.value import context_study as study
from scripts.value.context_units import extract


def fake(prompt):
    return {"reply": "New", "elapsed_us": 100, "finish": "stop",
            "input_tokens": 140, "output_tokens": 4}


def capture():
    frames, observations, details = [], {}, []
    for i in range(5):
        texts = ["First\nOld.", "Second\nNew.", "Third\nLong story. A piece. Some extra words."]
        question = f"Which case is {i}?"
        frame = extract(question, texts, True)
        task = study.Input(f"{i:064x}", i, i, question, frame, texts)
        scores = ({n: 0 for n in frame.fragments.ids}, {n: 0 for n in frame.documents.ids})
        packed, detail = study.build(task, scores)
        observations[task.key] = {"references": ["New"], "positive": [1], "needed": 1}
        frames.append(packed)
        details.append(detail)
    stream = io.StringIO()
    answers.record(trial.schedule("hotpotqa", frames), fake, stream)
    calls = [json.loads(s) for s in stream.getvalue().splitlines()]
    return frames, observations, details, calls


def test_recount_full_arms_and_alignment_and_reject_prompt_or_grade_change():
    frames, truth, details, calls = capture()
    rows = trial.grade("hotpotqa", frames, truth, details, calls)
    assert len(rows) == 35 and all(r["exact"] for r in rows)
    report = trial.measure("hotpotqa", details, rows)
    assert report["n"] == 5 and report["calls"] == 35
    assert report["arms"]["B"]["all_sources_touched"] == 5
    assert report["arms"]["W"]["em"] == 1 and not report["tests"]["W"]["saved"]
    for name in ("exact", "prompt_sha256", "id", "arm", "passages"):
        changed = deepcopy(rows)
        changed[0][name] = False if name == "exact" else "other"
        with pytest.raises(ValueError):
            trial.measure("hotpotqa", details, changed)
    with pytest.raises(ValueError):
        trial.measure("hotpotqa", details, rows[:-1])
    calls.reverse()
    with pytest.raises(ValueError):
        trial.grade("hotpotqa", frames, truth, details, calls)


def test_savings_does_not_imply_incremental_learning():
    before = {"em": 0.5, "f1": 0.6, "input_tokens": 1000, "elapsed_us": 1000}
    cur = {**before, "input_tokens": 690, "elapsed_us": 740}
    assert trial.saved(before, cur)
    assert not trial.better(cur, cur)
    assert trial.better(cur, {**cur, "em": 0.53})
    assert not trial.better(cur, {**cur, "em": 0.53, "input_tokens": 800})
    assert not trial.saved(before, {**cur, "f1": 0.58})
    assert not trial.saved(before, {**cur, "em": 0.48})
    assert not trial.saved(before, {**cur, "elapsed_us": 751})
