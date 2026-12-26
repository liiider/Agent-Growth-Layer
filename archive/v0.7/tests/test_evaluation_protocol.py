import json
from copy import deepcopy
from pathlib import Path

import pytest

from benchmark.blind import reviewed_cases
from benchmark.protocol import (
    CLAIMS,
    canonical,
    check_bank,
    qualification,
    seal,
    take,
    unpack,
)


def dummy():
    """Synthetic data only. No release file is ever opened in tests."""
    result = []
    for i, case in enumerate(reviewed_cases()):
        case["id"] = f"demo_{i}"
        case["initial"] = f"synthetic event {i}"
        case["correction"] = f"rule-{i}-choose A otherwise B"
        case["actions"] = {k: f"category{i}/{k}" for k in case["actions"]}
        case["far_actions"] = {k: f"alternate{i}/{k}" for k in case["far_actions"]}
        for j, p in enumerate(case["probes"]):
            p["task"] = f"synthetic probe {i} and {j}"
        result.append(case)
    return result


def test_partition_validation_rejects_rule_and_task_overlap():
    cases = reviewed_cases()
    check_bank(cases, 3)
    other = dummy()
    check_bank(other, 3, cases)
    for key in ("id", "correction", "initial", "actions", "far_actions"):
        broken = deepcopy(other)
        broken[0][key] = cases[0][key]
        with pytest.raises(ValueError):
            check_bank(broken, 3, cases)
    broken = deepcopy(other)
    broken[0]["probes"][0]["task"] = "  " + cases[-1]["probes"][1]["task"] + "!!!"
    with pytest.raises(ValueError):
        check_bank(broken, 3, cases)
    broken = deepcopy(other)
    original = cases[-1]["probes"][1]["task"]
    broken[0]["probes"][0]["task"] = original.replace("5000", "5100")
    assert broken[0]["probes"][0]["task"] != original
    with pytest.raises(ValueError):
        check_bank(broken, 3, cases)


def test_partition_requires_two_opposite_pairs_and_uniform_domains():
    cases = reviewed_cases()
    for remove in (False, True):
        sample = deepcopy(cases)
        if remove:
            sample.pop()
        else:
            sample[0]["domain"] = sample[-1]["domain"]
        with pytest.raises(ValueError):
            check_bank(sample, 3)
    c = cases[0]
    c["probes"][0]["gold"] = c["probes"][1]["gold"]
    with pytest.raises(ValueError):
        check_bank(cases, 3)


def test_private_pack_never_opens_on_wrong_confirmation_or_reuse(tmp_path: Path):
    rows = dummy()
    meta = seal(rows, tmp_path, reviewed_cases(), per_domain=3)
    assert not any(c["correction"] in canonical(meta) for c in rows)
    assert meta["rules"] == 12 and meta["tasks"] == 48
    with pytest.raises(FileExistsError):
        seal(rows, tmp_path, reviewed_cases(), per_domain=3)
    with pytest.raises(ValueError):
        take(tmp_path, meta, "wrong", {"run": "test"})
    assert not (tmp_path / "opened.json").exists()
    payload = take(tmp_path, meta, meta["archive_sha256"], {"run": "test"})
    assert unpack(payload, meta, reviewed_cases()) == rows
    with pytest.raises(FileExistsError):
        take(tmp_path, meta, meta["archive_sha256"], {"run": "test"})
    assert json.loads((tmp_path / "opened.json").read_text())["run"] == "test"
    with pytest.raises(ValueError):
        unpack(payload + b"changed", meta, reviewed_cases())


def test_integrity_gate_precedes_receipt(tmp_path: Path):
    meta = seal(dummy(), tmp_path, reviewed_cases(), per_domain=3)
    with (tmp_path / "sealed.zip").open("ab") as f:
        f.write(b"bad")
    with pytest.raises(ValueError):
        take(tmp_path, meta, meta["archive_sha256"], {"run": "test"})
    assert not (tmp_path / "opened.json").exists()


def test_thresholds_use_unrounded_counts_and_non_regression():
    n = 32
    passable = dict(rules=n, net=39, wins=17, exception_delta=0, exception_raw=0,
                    transfer_delta=1, net_repairs=1,
                    repeats_avoided=1, stable_rules=16, net_raw=1, net_placebo=1)
    assert set(qualification(**passable)) == set(CLAIMS)
    assert all(qualification(**passable).values())
    for field, bad in (("net", 38), ("wins", 16), ("stable_rules", 15),
                       ("exception_delta", -1), ("exception_raw", -1),
                       ("transfer_delta", 0), ("net_repairs", 0),
                       ("repeats_avoided", 0), ("net_raw", 0), ("net_placebo", 0)):
        assert not all(qualification(**(passable | {field: bad})).values())


def test_one_release_requires_both_models_on_the_same_sealed_bank(tmp_path, monkeypatch):
    import sys

    from benchmark import measure, registry

    private = tmp_path / "data/agl-private/h1"
    fake = tmp_path / "benchmark"
    fake.mkdir()
    rows = dummy()
    meta = seal(rows, private, reviewed_cases(), per_domain=3)
    (fake / "holdout.json").write_text(canonical(meta), encoding="utf8")
    spec = json.loads(registry.SPEC.read_text(encoding="utf8"))
    spec["bank"]["holdout"].update(rules=12, per_domain=3)
    manifest = registry.manifest()
    lock = tmp_path / "lock.json"
    lock.write_text(canonical(manifest), encoding="utf8")
    monkeypatch.setattr(registry, "LOCK", lock)
    monkeypatch.setattr(registry, "HERE", fake)
    monkeypatch.setattr(measure, "HERE", fake)
    monkeypatch.setattr(measure, "locked", lambda: spec)
    monkeypatch.setattr(measure, "application", lambda: "a" * 64)
    monkeypatch.setattr(measure, "runtime", lambda *args: (
        tmp_path, {"qwen": tmp_path, "gemma": tmp_path},
    ))
    monkeypatch.setattr(sys, "argv", [
        "measure", "release", "--runtime", ".", "--consume-once", meta["archive_sha256"],
    ])
    receivers = []

    def stub_run(folder, cases, binary, model, info):
        assert (private / "opened.json").exists()
        assert info["split"] == "holdout" and cases == rows
        assert info["bank_sha256"] == meta["bank_sha256"]
        receivers.append(info["target"])
        folder.mkdir(parents=True)
        (folder / "evidence.json").write_text(canonical({"meta": info, "trace": []}))
        return {"score": {"E-S": {}}}

    def check_mock(doc, cases, expected):
        assert expected == doc["meta"]
        return {"checks": {"ok": expected["target"] == "qwen"}}

    monkeypatch.setattr(measure, "run", stub_run)
    monkeypatch.setattr(measure, "verify_document", check_mock)
    measure.main()
    assert receivers == ["qwen", "gemma"]
    verdict = json.loads((private / "results/verdict.json").read_text())
    assert verdict["qualified"] is False
    with pytest.raises(ValueError, match="Prior release"):
        measure.main()
    assert receivers == ["qwen", "gemma"]
