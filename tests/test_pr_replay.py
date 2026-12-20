"""Guard the frozen public evaluation against hindsight and role leakage."""

import json

from scripts.pr_evidence import JOBS, cases, frame, reference, simple


def test_freeze_commits_and_attempts_no_future_information():
    sample = cases()
    assert len(sample) == 20 and len({p["number"] for p in sample}) == 20
    row = next(p for p in sample if p["number"] == 2926)
    for seconds, expected in [(90, 1), (900, 2)]:
        cut = frame(row, seconds)
        assert cut["runs"][0]["run_attempt"] == expected
        payload = json.dumps(cut)
        assert "collected" not in payload and row["base"] not in payload
        assert "2026-11-11T17:01:16Z" not in payload
        for attempt in row["runs"][0]["attempts"]:
            for job in attempt["jobs"]:
                if job["completed_at"] and job["completed_at"] > cut["at"]:
                    assert job["completed_at"] not in payload
                if attempt["number"] > expected:
                    assert str(job["id"]) not in payload


def test_reference_and_simple_control_do_not_consume_agl_answers():
    row = cases()[0]
    cut = frame(row, 90)
    assert [i["result"] for i in simple(cut)] == ["wait"] * len(JOBS)
    assert reference(row, 90) == ["wait"] * len(JOBS)
    assert reference(row, 900) == ["failure", "success", "success"]
    row["runs"][0]["branch"] = "wrong"
    assert reference(row, 900) == ["unknown"] * len(JOBS)


def test_independent_roles_on_one_pr(tmp_path):
    import asyncio

    import pytest

    pytest.importorskip("mcp")
    from scripts.verify_pr import pair

    result = asyncio.run(pair(cases()[0], tmp_path))
    assert result["developer"]["states"] == ["wait"] * 3
    assert result["reviewer"]["states"] == ["failure", "success", "success"]
    assert result["changed"] == 3 and result["recheck"] == "blocked"
    assert result["receipts"] == 3
    before = (tmp_path / "2921/dev/first.json").read_text(encoding="utf8")
    assert "failure" not in before and "success" not in before
    assert not (tmp_path / "2921/review/first.json").exists()


def test_online_sample_bridge_is_fixed_to_public_reads(monkeypatch):
    import subprocess

    import httpx
    import pytest

    from scripts.live_pr import PublicAPI

    seen = []

    def run(args, **kwargs):
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=b"HTTP/2.0 200 OK\nX-Test: y\n\n{}")

    monkeypatch.setattr(subprocess, "run", run)
    bridge = PublicAPI()
    root = "https://api.github.com/repos/mainmatter/mainmatter.com"
    with httpx.Client(transport=bridge) as client:
        assert client.get(root + "/pulls/2921").json() == {}
        with pytest.raises(ValueError):
            client.post(root + "/pulls/2921")
        with pytest.raises(ValueError):
            client.get(root + "/issues")
        with pytest.raises(ValueError):
            client.get("https://other.invalid")
    assert len(seen) == 1 and "GET" in seen[0] and "--include" in seen[0]
