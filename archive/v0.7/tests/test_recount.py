"""Independent tally against manually constructed decisions, no hidden data or inference."""

from copy import deepcopy
from pathlib import Path

import httpx
import pytest

from benchmark.blind import reviewed_cases
from benchmark.calibration import collect, score
from benchmark.measure import Recorder, document, encode
from benchmark.protocol import hash_value
from benchmark.recount import recount, verify_document


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    cases = reviewed_cases()[:2]
    folder: Path = tmp_path_factory.mktemp("public")
    calls = []

    def choose(_messages, codes):
        calls.append({"letter": "A", "input_tokens": 20, "output_tokens": 1,
                      "elapsed_us": len(calls) + 1})
        return codes["A"]

    trials = collect(cases, choose, folder / "synthetic.db")
    i = 0
    for t in trials:
        case = next(c for c in cases if c["id"] == t["id"])
        key = case["probes"][t["index"]]["gold"]
        for name, decision in t["arms"].items():
            target = {"A": case["default"], "C": key, "S": case["default"],
                      "E": key, "P": case["target"]}[name]
            decision["action"] = target
            calls[i]["letter"] = next(k for k, v in t["codes"].items() if v == target)
            i += 1
    return cases, trials, calls


def test_independent_tally_matches_hand_calculation_and_original_score(sample):
    cases, trials, calls = sample
    evidence = encode(trials, calls)
    result = recount(cases, evidence)
    assert result["score"] == score(cases, trials)
    assert result["arms"]["E"]["input_tokens"] == 960
    assert result["arms"]["E"]["repeat"] == 0
    assert result["arms"]["A"]["repeat"] == 24
    assert result["arms"]["P"]["misapplied"] == 24
    assert result["comparisons"]["E-S"]["fixed"] == 24
    assert result["comparisons"]["E-S"]["fully_repaired_rules"] == 2
    assert result["comparisons"]["E-S"]["net_rules_won"] == 2
    assert result["comparisons"]["E-S"]["lost"] == 0
    assert result["comparisons"]["E-C"]["won"] == 0
    assert result["comparisons"]["E-S"]["regressed_to_default"] == 0
    assert result["comparisons"]["E-S"]["substituted"] == 0
    assert result["comparisons"]["E-S"]["net_rules_tied"] == 0
    assert result["comparisons"]["E-S"]["by_rule"] == {c["id"]: 12 for c in cases}
    assert result["comparisons"]["E-S"]["leave_one_out_pp"] == [50, 50]
    assert all(result["checks"].values())


def test_a_new_error_is_not_a_fix_and_a_single_bad_order_breaks_stability(sample):
    cases, trials, calls = deepcopy(sample)
    row = trials[0]
    c = cases[0]
    other = next(x for x in c["actions"] if x not in {c["default"], c["target"]})
    row["arms"]["E"]["action"] = other
    calls[list(row["arms"]).index("E")]["letter"] = next(
        k for k, v in row["codes"].items() if v == other
    )
    result = recount(cases, encode(trials, calls))
    assert result["score"] == score(cases, trials)
    assert result["comparisons"]["E-S"]["fixed"] == 23
    assert result["comparisons"]["E-S"]["substituted"] == 1
    assert result["comparisons"]["E-S"]["leave_one_out_pp"] == [45.83, 50]
    assert result["arms"]["E"]["repeat"] == 0
    assert result["score"]["E"]["stable_correct"] == 7
    assert result["score"]["E"]["rules_passed"] == 1


def test_transfer_regression_offsets_a_repair(sample):
    cases, trials, calls = deepcopy(sample)
    for i, row in enumerate(trials):
        case = cases[0]
        if case["probes"][row["index"]]["gold"] == case["target"]:
            for name, key in (("S", "target"), ("E", "default")):
                action = case[key]
                row["arms"][name]["action"] = action
                calls[i * 5 + list(row["arms"]).index(name)]["letter"] = next(
                    k for k, v in row["codes"].items() if v == action
                )
            break
    result = recount(cases, encode(trials, calls))
    paired = result["comparisons"]["E-S"]
    assert paired["regressed_to_default"] == 1 and paired["fixed"] == 23
    assert paired["net"] == 22 and paired["fully_repaired_rules"] == 1


def test_retrieval_miss_is_kept_in_the_denominator(sample):
    cases, trials, calls = deepcopy(sample)
    for i, t in enumerate(trials[:6]):
        snap = t["snapshot"]
        snap["candidate_returned"] = False
        for name in "EP":
            snap["hints"][name] = snap["hints"]["S"]
            t["arms"][name] = t["arms"]["S"].copy()
            source = calls[i * 5 + list(t["arms"]).index("S")]
            calls[i * 5 + list(t["arms"]).index(name)]["letter"] = source["letter"]
    result = recount(cases, encode(trials, calls))
    assert result["score"] == score(cases, trials)
    assert result["candidate_hits"] == 7
    assert result["score"]["per_class_decisions"] == 24
    assert result["calls"] == 240


@pytest.mark.parametrize("key", [
    "letter", "action", "prompt_sha256", "call", "input_tokens", "output_tokens",
    "order", "snapshot", "initial", "cross", "duplicate", "missing", "index", "placebo",
])
def test_reject_wrong_exposure_missing_pairs_or_invalid_calls(sample, key):
    cases, trials, calls = sample
    trace = deepcopy(encode(trials, calls))
    row = trace[0]
    answer = row["answers"]["012"]["E"]
    if key == "order":
        row["answers"]["001"] = row["answers"].pop("012")
    elif key == "snapshot":
        row["snapshot"]["experience_id"] = trace[-1]["snapshot"]["experience_id"]
    elif key in ("initial", "cross", "placebo"):
        row["snapshot"]["hints"]["P" if key == "placebo" else "E"] += (
            cases[0]["initial"] if key == "initial" else cases[-1]["correction"]
        )
    elif key == "missing":
        row["answers"]["012"].pop("S")
    elif key == "duplicate":
        trace.append(row)
    elif key == "index":
        row["index"] = False
    elif key == "letter":
        answer[key] = "B" if answer[key] == "A" else "A"
    else:
        answer[key] = -1
    with pytest.raises(ValueError):
        recount(cases, trace)


def test_recorder_captures_reply_and_usage():
    def send(request):
        import json

        data = json.loads(request.content)
        assert data["temperature"] == 0 and data["seed"] == 42
        assert not data["cache_prompt"] and data["grammar"] == "root ::= [ABC]"
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "B"}}],
            "usage": {"prompt_tokens": 75, "completion_tokens": 1},
        })

    with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(send)) as client:
        rec = Recorder(client)
        assert rec([], {"A": "other", "B": "right", "C": "wrong"}) == "right"
        assert rec.calls[0]["letter"] == "B" and rec.calls[0]["input_tokens"] == 75


def test_document_integrity_and_denominator(sample):
    cases, trials, calls = sample
    meta = {"split": "test", "bank_sha256": hash_value(cases)}
    doc = document(cases, meta, trials, calls)
    assert verify_document(doc, cases, meta)["calls"] == 240
    with pytest.raises(ValueError):
        verify_document(doc, cases, meta | {"split": "holdout"})
    with pytest.raises(ValueError):
        verify_document(doc, cases[:1], meta)
    changed = deepcopy(doc)
    changed["result"]["score"]["E"]["transfer"] -= 1
    with pytest.raises(ValueError):
        verify_document(changed, cases, meta)
    with pytest.raises(ValueError):
        encode(trials, [])
    with pytest.raises(ValueError):
        encode(trials, [*calls, calls[0]])
