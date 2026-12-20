"""The standard integration has a fixed identity and a read-only source."""

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

import httpx
import pytest

from starter.gateway import Gateway, invoke

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def folder(tmp_path):
    for name in ("config.json", "orders.json"):
        shutil.copyfile(ROOT / "starter" / name, tmp_path / name)
    return tmp_path


def get(service, subject="Q196", **options):
    code, result = invoke(service, "get_context", {"subject": subject, **options})
    assert code == 0, result
    return result


def test_read_current_evidence_and_verify_again_after_restart(folder):
    brief = get(Gateway(folder))
    assert brief["status"] == "ready"
    assert "合单调货" in str(brief) and "登记替换" not in str(brief)
    assert "仓库编号" not in str(brief)
    assert "仓库编号" in str(get(Gateway(folder), expand=True))
    assert "private" not in str(brief) and "trace" not in brief
    args = {"run_id": brief["run_id"]}
    assert invoke(Gateway(folder), "recheck_context", args) == (0, brief)
    rows = read(folder / "orders.json")
    rows["Q196"]["decision"]["hold"] = True
    write(folder / "orders.json", rows)
    code, stale = invoke(Gateway(folder), "recheck_context", args)
    assert code != 0 and "context" not in stale
    assert get(Gateway(folder))["status"] == "blocked"


def test_another_workflow_needs_only_mapping_and_data_changes(folder):
    config = read(folder / "config.json")
    config.update(workflow="repair", subjects=["R7"])
    config["fields"].update(subject="ticket.number", progress="ticket.current")
    write(folder / "config.json", config)
    case = read(folder / "orders.json")["Q196"]
    case["ticket"] = {"number": "R7", "current": "已报修，待核对备件"}
    case["workflow"] = "repair"
    case["decision"].update(rule="repair.2", action="查询保修记录", basis="查设备档案")
    case["decision"].pop("guide", None)
    case["order"]["fact"] = "设备仍在保修期"
    write(folder / "orders.json", {"R7": case})
    result = get(Gateway(folder), "R7")
    assert "待核对备件" in str(result) and "查设备档案" in str(result)
    assert "调货" not in str(result)


def test_recheck_only_rejects_the_affected_order_when_rules_change(folder):
    service = Gateway(folder)
    original = {key: get(service, key) for key in ("Q196", "Q112")}
    rows = read(folder / "orders.json")
    for row in rows.values():
        row["decision"]["version"] = "rules.3"
    rows["Q196"]["decision"].update(rule="D1@3", action="联系客户", basis="核对紧急程度")
    write(folder / "orders.json", rows)
    current = Gateway(folder)
    code, result = invoke(current, "recheck_context", {"run_id": original["Q196"]["run_id"]})
    assert code == 3 and "context" not in result
    assert "联系客户" in str(get(current))
    code, result = invoke(current, "recheck_context", {"run_id": original["Q112"]["run_id"]})
    assert code == 0 and result == original["Q112"]


def test_operator_configuration_change_requires_restart_and_fresh_identity(folder):
    service = Gateway(folder)
    args = {"run_id": get(service)["run_id"]}
    config = read(folder / "config.json")
    config["workspace"] = "other"
    write(folder / "config.json", config)
    assert invoke(service, "recheck_context", args)[0] == 3
    changed = Gateway(folder)
    for name, payload in [("get_context", {"subject": "Q196"}), ("recheck_context", args)]:
        code, result = invoke(changed, name, payload)
        assert code == 4 and "context" not in result


@pytest.mark.parametrize("url,token", [
    ("http://orders.invalid", "fake"), ("https://orders.invalid", ""),
    ("https://orders.invalid/?q=old", "fake"), ("https://agent@orders.invalid", "fake"),
    ("https://orders.invalid", "has spaces"), ("https://orders.invalid", "line\nbreak"),
])
def test_bad_endpoint_or_credential_is_rejected_at_startup(folder, monkeypatch, url, token):
    from agent_growth.project import ProjectError

    config = read(folder / "config.json")
    config["source"] = "https"
    write(folder / "config.json", config)
    monkeypatch.setenv("AGL_CONTEXT_URL", url)
    monkeypatch.setenv("AGL_CONTEXT_TOKEN", token)
    with pytest.raises(ProjectError) as caught:
        Gateway(folder)
    assert url not in str(caught.value)
    assert not token or token not in str(caught.value)


def test_https_private_ca_is_host_only_and_never_disables_verification(folder, monkeypatch):
    import ssl

    import certifi
    from agent_growth.project import ProjectError

    config = read(folder / "config.json")
    config["source"] = "https"
    write(folder / "config.json", config)
    monkeypatch.setenv("AGL_CONTEXT_URL", "https://orders.invalid")
    monkeypatch.setenv("AGL_CONTEXT_TOKEN", "fake")
    for bad in ("", "relative.pem", str(folder / "orders.json"), str(folder / "missing.pem")):
        monkeypatch.setenv("AGL_CONTEXT_CA_FILE", bad)
        with pytest.raises(ProjectError):
            Gateway(folder)
    monkeypatch.setenv("AGL_CONTEXT_CA_FILE", certifi.where())
    source = Gateway(folder).source
    assert isinstance(source.verify, ssl.SSLContext)
    assert source.verify.check_hostname and source.verify.verify_mode == ssl.CERT_REQUIRED


@pytest.mark.parametrize("field,value", [
    ("actor", "other"), ("role", "owner"), ("allowed", False),
])
def test_no_identity_override_or_old_result_after_revocation(folder, field, value):
    service = Gateway(folder)
    initial = get(service)
    assert invoke(service, "get_context", {"subject": "Q196", "role": "owner"})[0] != 0
    assert invoke(service, "get_context", {"subject": "Q503"})[0] != 0
    assert invoke(service, "attest", {})[0] != 0
    rows = read(folder / "orders.json")
    rows["Q196"]["access"][field] = value
    write(folder / "orders.json", rows)
    for tool, args in (("get_context", {"subject": "Q196"}),
                       ("recheck_context", {"run_id": initial["run_id"]})):
        code, result = invoke(service, tool, args)
        assert code != 0 and "context" not in result and "调货" not in str(result)


def test_wrong_object_expiry_and_bad_hints_never_supply_evidence(folder):
    service = Gateway(folder)
    rows = read(folder / "orders.json")
    item = rows["Q196"]
    item["decision"]["guide"]["hits"]["results"][0]["content"] = "旧制度"
    write(folder / "orders.json", rows)
    packet = get(service, expand=True)
    assert packet["status"] == "ready"
    assert "旧制度" not in str(packet) and "仓库编号" not in str(packet)
    item["order"]["valid_until"] = "2001-01-01T00:00:00Z"
    write(folder / "orders.json", rows)
    assert get(service)["status"] == "blocked"
    item["order"]["number"] = "Q112"
    write(folder / "orders.json", rows)
    assert invoke(service, "get_context", {"subject": "Q196"})[0] != 0


def test_https_adapter_is_fixed_read_only_bounded_and_never_falls_back(folder, monkeypatch):
    config = read(folder / "config.json")
    config["source"] = "https"
    write(folder / "config.json", config)
    row = read(folder / "orders.json")["Q196"]
    responses = [
        httpx.Response(200, json=row), httpx.Response(403, text="secret diagnostics"),
        httpx.Response(307, headers={"location": "https://other.invalid"}),
        httpx.Response(200, json={"x": "x" * 1_048_576}), httpx.Response(200, text="broken"),
    ]
    requests = []

    def read_only(request):
        requests.append(request)
        assert request.method == "GET" and request.url.host == "orders.invalid"
        assert request.url.params == httpx.QueryParams(subject="Q196")
        assert request.headers["Authorization"] == "Bearer dummy-token"
        return responses.pop(0)

    monkeypatch.setenv("AGL_CONTEXT_URL", "https://orders.invalid/v1/context")
    monkeypatch.setenv("AGL_CONTEXT_TOKEN", "dummy-token")
    service = Gateway(folder, transport=httpx.MockTransport(read_only))
    assert invoke(service, "get_context", {"subject": "Q503"})[0] != 0 and not requests
    assert get(service)["status"] == "ready"
    for _ in range(4):
        code, result = invoke(service, "get_context", {"subject": "Q196"})
        assert code and "context" not in result
        assert not any(word in str(result) for word in ("dummy-token", "diagnostics", "调货"))
    assert len(requests) == 5


def test_real_starter_mcp_transport_is_read_only(tmp_path):
    mcp = pytest.importorskip("mcp")
    from mcp.client.stdio import stdio_client

    # Run from a copied project. The original order sources and runtime stay untouched.
    project = tmp_path / "starter"
    project.mkdir()
    for src in (ROOT / "starter").iterdir():
        if src.suffix in {".py", ".json"}:
            shutil.copyfile(src, project / src.name)

    async def check():
        env = dict(PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "sdk/python")]),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        params = mcp.StdioServerParameters(
            command=sys.executable, args=["-B", "-m", "starter", "mcp"], cwd=tmp_path, env=env,
        )
        async with stdio_client(params) as streams, mcp.ClientSession(*streams) as client:
            await client.initialize()
            tools = {t.name for t in (await client.list_tools()).tools}
            assert tools == {"get_context", "recheck_context"}
            result = await client.call_tool("get_context", {"subject": "Q196"})
            assert not result.isError
            args = {"run_id": result.structuredContent["run_id"]}
            assert not (await client.call_tool("recheck_context", args)).isError
            bad = await client.call_tool("get_context", {"subject": "Q196", "actor": "other"})
            assert bad.isError

    asyncio.run(asyncio.wait_for(check(), timeout=90))


def test_demo_proof_matches_actual_cases_and_a_strong_baseline():
    from starter.demo import compare

    report = read(ROOT / "docs/testing/v0.6/replay.json")
    result = compare(report)
    assert result["passed"]
    assert result["reference_only"]["missed"] == ["Q196", "Q398", "Q744", "Q951"]
    for strategy in ("full_table", "agl"):
        assert result[strategy] == {"missed": [], "false_blocks": [], "kept": 16, "stopped": 9}
    report["rows"][0]["old_blocked"] = True
    assert not compare(report)["passed"]
