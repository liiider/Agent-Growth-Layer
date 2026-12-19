"""Use the actual outgoing HTTP body as evidence of an isolated two-message window."""

from pathlib import Path

import httpx
import pytest

from benchmark.protocol import hash_value
from scripts.value import window_pack as pack
from scripts.value import window_run as run
from scripts.value.decisions import prompt_hash
from scripts.value.robust_study import save

BODY = [{"role": "system", "content": "one"}, {"role": "user", "content": "two"}]


def request(payload):
    return httpx.Request("POST", "http://127.0.0.1:3712/v1/chat/completions", json=payload)


def test_require_exactly_one_outbound_prompt_with_cache_off():
    data = {**pack.WIRE, "messages": BODY}
    audit = run.Audit()
    audit.expect(BODY)
    audit.check_request(request(data))
    assert audit.finish() == hash_value(data)
    with pytest.raises(ValueError):
        audit.finish()
    with pytest.raises(ValueError):
        audit.check_request(request(data))
    for changed in [{"cache_prompt": True}, {"previous_response_id": "prior"},
                    {"messages": BODY + [{"role": "assistant", "content": "old"}]}]:
        check = run.Audit()
        check.expect(BODY)
        with pytest.raises(ValueError):
            check.check_request(request({**data, **changed}))
    with pytest.raises(ValueError):
        audit.expect([BODY[0], {"role": "assistant", "content": "old"}])


def test_no_history_arm_reads_only_the_unlabeled_current_file(tmp_path: Path):
    save(tmp_path / "current.json", [{"id": "q"}])
    for arm in "FHZ":
        assert pack.packet(tmp_path, arm) == ([{"id": "q"}], {}, {})
    save(tmp_path / "methods.json", {"x": ["end", "larger"]})
    assert pack.packet(tmp_path, "D")[1] == {"x": ["end", "larger"]}
    with pytest.raises(FileNotFoundError):
        pack.packet(tmp_path, "J")


def test_actual_recording_checks_two_distinct_clients_without_reusing_chat():
    def respond(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "A"}}],
                                         "usage": {"prompt_tokens": 22, "completion_tokens": 1}})

    for _ in range(2):
        with httpx.Client(base_url="http://127.0.0.1:3712",
                          transport=httpx.MockTransport(respond)) as client:
            call = run.observe(client)
            record = call(BODY)
            assert record["prompt"] == prompt_hash(BODY)
            assert record["body"] == hash_value({**pack.WIRE, "messages": BODY})
            assert record["letter"] == "A" and record["output_tokens"] == 1


def test_fresh_runs_may_change_process_and_elapsed_time_but_not_what_was_transferred():
    from copy import deepcopy

    snapshot = {"wire": pack.WIRE, "folds": {
        "0": {"writer": {"process": "old", "elapsed_us": 101, "counts": "stable"},
              "current": "frozen"},
    }}
    new = deepcopy(snapshot)
    new["folds"]["0"]["writer"].update(process="new", elapsed_us=92)
    run.match_inputs(snapshot, new)
    new["folds"]["0"]["writer"]["counts"] = "different"
    with pytest.raises(ValueError):
        run.match_inputs(snapshot, new)
    assert snapshot["folds"]["0"]["writer"]["counts"] == "stable"
