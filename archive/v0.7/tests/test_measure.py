"""Exercise the frozen protocol without model weights, real holdout data or a network."""

import json
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path

import httpx
import pytest

from benchmark import measure, recount, registry
from benchmark.blind import reviewed_cases
from benchmark.protocol import canonical, hash_value, sha


def test_pre_registered_sources_and_standards():
    spec = registry.locked()
    assert registry.text_sha(registry.LOCK) == (
        "2a8204a34044bab92e50df427f1be22a122ea802077b32248c902b3e4765beb8"
    )
    assert spec["bank"]["orders"] == list(recount.ORDERS)
    assert set(spec["arms"]) == set(recount.ARMS)
    assert spec["bank"]["development"]["usable_for_release"] is False
    assert spec["bank"]["holdout"]["exposures"] == 1
    assert spec["minimums"]["gain_pp"] == 5
    models = spec["inference"]["models"]
    assert {item["id"] for item in models} == {"qwen", "gemma"}
    assert len({item["sha256"] for item in models}) == 2


@pytest.fixture()
def snapshot(tmp_path, monkeypatch):
    lock = tmp_path / "locked.json"
    lock.write_text(canonical(registry.manifest()), encoding="utf8")
    monkeypatch.setattr(registry, "LOCK", lock)
    spec = registry.locked()
    for key, value in spec["training"].items():
        monkeypatch.setenv("AGL_" + key.upper(), str(value))
    monkeypatch.setenv("AGL_AUDIT_TOKEN", "")
    return spec


def test_lock_rejects_mutated_protocol_or_input(snapshot):
    assert registry.locked()["primary"] == "E-S"
    updated = registry.manifest()
    updated["files"]["standard.json"] = "0" * 64
    registry.LOCK.write_text(canonical(updated), encoding="utf8")
    with pytest.raises(ValueError, match="standard.json"):
        registry.locked()


def test_runtime_includes_the_actual_backend_libraries(snapshot, tmp_path):
    path = tmp_path / "llama"
    path.mkdir()
    (path / "llama-server.exe").write_bytes(b"launcher")
    library = path / "llama-server-impl.dll"
    library.write_bytes(b"actual implementation")
    (tmp_path / "qwen.gguf").write_bytes(b"weights")
    options = snapshot["inference"]
    options["server_sha256"] = sha(b"launcher")
    options["libraries_sha256"] = hash_value({library.name: sha(library.read_bytes())})
    options["models"][0]["sha256"] = sha(b"weights")
    binary, targets = measure.runtime(tmp_path, snapshot, "qwen")
    assert binary.name == "llama-server.exe" and list(targets) == ["qwen"]
    library.write_bytes(b"another implementation")
    with pytest.raises(ValueError, match="libraries"):
        measure.runtime(tmp_path, snapshot, "qwen")


def mock_server(choices):
    @contextmanager
    def start(*args):
        def respond(request):
            data = json.loads(request.content)
            assert len(data["messages"]) == 2 and data["cache_prompt"] is False
            return httpx.Response(200, json={
                "choices": [{"message": {"content": next(choices)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 1},
            })
        with httpx.Client(base_url="http://test", transport=httpx.MockTransport(respond)) as client:
            yield client
    return start


def test_complete_mock_replays_both_models_and_audits_storage(snapshot, tmp_path, monkeypatch):
    cases = reviewed_cases()
    build = registry.application()
    docs = []
    for target in ("qwen", "gemma"):
        folder = tmp_path / target
        monkeypatch.setattr(measure, "server", mock_server(iter("A" * 1440)))
        meta = registry.identity(snapshot, target, "development", build)
        result = measure.run(folder, cases, tmp_path, tmp_path, meta)
        assert result["score"]["E"]["balanced_pct"] == 33.33
        assert result["score"]["E-S"]["balanced_pp"] == 0
        assert not any(result["comparisons"]["E-S"]["by_rule"].values())
        assert not all(result["checks"].values())
        assert len((folder / "events.jsonl").read_text().splitlines()) == 1440
        docs.append(recount.read_document(folder / "evidence.json"))
    pair = recount.verify_public(docs, snapshot, expected_build=build)
    assert len(pair) == 2 and [x["calls"] for x in pair] == [1440, 1440]
    assert recount.verify_public(docs[:1], snapshot)[0] == pair[0]
    with pytest.raises(ValueError, match="Wrong run"):
        measure.release_verdict(tmp_path, cases, snapshot, build)
    with pytest.raises(ValueError, match="model"):
        recount.verify_public([docs[0], docs[0]], snapshot)
    with pytest.raises(ValueError, match="build"):
        recount.verify_public(docs, snapshot, expected_build="a" * 64)
    different = deepcopy(docs)
    different[0]["meta"]["app_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="build"):
        recount.verify_public(different, snapshot)
    # A valid single-model trace with a different generic seed must fail pairing.
    changed = deepcopy(docs[0])
    first = changed["trace"][0]
    first["snapshot"]["hints"]["S"] += " changed"
    with pytest.raises(ValueError, match="prompts"):
        recount.check_conditions([changed, docs[1]])
    with pytest.raises(ValueError, match="Journal"):
        docs[0]["trace"][0]["answers"]["012"]["E"]["input_tokens"] += 1
        measure.verify_journal(tmp_path / "qwen/events.jsonl", docs[0]["trace"])
    db = tmp_path / "qwen/study.db"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE experiences SET feedback = 'modified'")
        conn.commit()
    with pytest.raises(ValueError, match="Experience"):
        measure.audit_database(db, cases, docs[0]["trace"], snapshot["training"])


@pytest.mark.parametrize("bad", ["?", "A B", " A", ""])
def test_failed_call_stops_immediately_and_cannot_generate_result(
    snapshot, tmp_path, monkeypatch, bad,
):
    monkeypatch.setattr(measure, "server", mock_server(iter(["A", bad])))
    meta = registry.identity(snapshot, "qwen", "development", registry.application())
    folder = tmp_path / "bad"
    with pytest.raises(RuntimeError, match="decision"):
        measure.run(folder, reviewed_cases(), tmp_path, tmp_path, meta)
    error = json.loads((folder / "invalid.json").read_text())
    assert error["recorded_calls"] == 1
    assert not (folder / "result.json").exists() and not (folder / "evidence.json").exists()


def test_no_duplicate_properties_or_nan_in_evidence(tmp_path: Path):
    path = tmp_path / "trace.json"
    for data in ('{"meta":{"model":"a","model":"b"}}', '{"count":NaN}'):
        path.write_text(data, encoding="utf8")
        with pytest.raises(ValueError):
            recount.read_document(path)


def test_dev_entry_point_cannot_take_a_private_pack(snapshot, tmp_path, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "argv", ["measure", "dev", "--model", "qwen", "--runtime", "."])
    monkeypatch.setattr(measure, "HERE", tmp_path / "benchmark")
    monkeypatch.setattr(measure, "runtime", lambda *args: (tmp_path, {"qwen": tmp_path}))
    monkeypatch.setattr(measure, "take", lambda *args: pytest.fail("Opened private bank"))
    observed = []

    def stub_run(folder, cases, binary, model, meta):
        observed.append((folder, cases, meta))
        return {"checks": {"ok": True}, "score": {"E-S": {}}}

    monkeypatch.setattr(measure, "run", stub_run)
    measure.main()
    [(output, bank, meta)] = observed
    assert output.parent.parent == tmp_path / "data/growth"
    assert meta["split"] == "development" and bank == reviewed_cases()
    assert not (tmp_path / "data/agl-private").exists()


@pytest.mark.parametrize("arguments", [
    ["release"], ["dev"], ["dev", "--model", "qwen", "--consume-once", "wrong"],
    ["release", "--model", "gemma", "--consume-once", "wrong"],
])
def test_deny_invalid_split_or_model_before_access(monkeypatch, arguments):
    import sys

    monkeypatch.setattr(sys, "argv", ["measure", *arguments, "--runtime", "missing"])
    monkeypatch.setattr(measure, "locked", lambda: pytest.fail("Unexpected protocol access"))
    with pytest.raises(SystemExit) as exc:
        measure.main()
    assert exc.value.code == 2
