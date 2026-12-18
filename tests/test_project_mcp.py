"""Test the actual stdio transport and MCP SDK. No mock server or external credentials."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from agent_growth.cli import execute

mcp = pytest.importorskip("mcp")
ROOT = Path(__file__).resolve().parents[1]

TOOLS = {
    "get_guidance",
    "record_experience",
    "submit_feedback",
    "search_skills",
    "get_evidence",
    "get_growth_report",
}


def test_host_discovers_six_tools_and_cannot_rebind_or_promote(tmp_path, monkeypatch):
    roots = [tmp_path / "project", tmp_path / "other"]
    for path in roots:
        path.mkdir()
        monkeypatch.chdir(path)
        assert execute(["init"])[0] == 0
    _, foreign = execute(["guide", "--task-id", "task", "--run-id", "attempt"])
    asyncio.run(asyncio.wait_for(session(roots[0], foreign["id"]), timeout=60))


async def session(path: Path, foreign_id: str):
    from mcp.client.stdio import stdio_client

    env = {
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "sdk/python")]),
        "AGL_DATABASE_URL": "sqlite:///unrelated.db",
    }
    for key in ("TEMP", "TMP", "TMPDIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    params = mcp.StdioServerParameters(
        command=sys.executable, args=["-B", "-m", "agent_growth", "mcp"], cwd=path, env=env
    )
    async with stdio_client(params) as streams, mcp.ClientSession(*streams) as host:
        await host.initialize()
        tools = (await host.list_tools()).tools
        assert {tool.name for tool in tools} == TOOLS
        for tool in tools:
            assert tool.inputSchema["additionalProperties"] is False
            assert not {"agent_id", "root", "project_id", "database"} & set(
                tool.inputSchema["properties"]
            )

        async def call(name, payload, *, expect_error=None):
            result = await host.call_tool(name, payload)
            body = json.loads(result.content[0].text)
            assert body == result.structuredContent
            assert result.isError == bool(expect_error), body
            assert "private-input" not in json.dumps(body)
            if expect_error:
                assert body["error"] == expect_error
            return body

        task = {"task_id": "task", "run_id": "attempt"}
        for forbidden in ("root", "project_id", "database", "agent_id", "cwd"):
            await call(
                "get_guidance", {**task, forbidden: "private-input"}, expect_error="invalid_request"
            )
        await call("approve_skill", {"id": "private-input"}, expect_error="invalid_request")
        assert (await call("get_growth_report", {}))["groups"] == {}
        guide = await call("get_guidance", task)
        assert guide["id"] != foreign_id and guide["rules"] and guide["prompt"]
        assert guide == await call("get_guidance", task)
        await call("get_evidence", {"kind": "guidance", "id": foreign_id}, expect_error="not_found")
        event = {
            **task,
            "guidance_id": guide["id"],
            "user_input": "private-input",
            "agent_output": "sanitized result",
            "injected_rules": [],
            "result_status": "corrected",
            "feedback": "Report test failures.",
            "execution_refs": ["host-1"],
        }
        await call(
            "record_experience", {**event, "guidance_id": foreign_id}, expect_error="conflict"
        )
        learn = await call("record_experience", event)
        assert learn == await call("record_experience", event)
        await call("record_experience", {**event, "feedback": "changed"}, expect_error="conflict")
        note = dict(
            event_id="note",
            experience_id=learn["experience_id"],
            feedback_type="human_corrected",
            content="Report test failures.",
        )
        assert await call("submit_feedback", note) == await call("submit_feedback", note)
        assert (await call("search_skills", {}))["skills"] == []
        trace = await call("get_evidence", {"kind": "run", "id": "attempt"})
        assert len(trace["sources"]["feedback"]) == 1
        report = await call("get_growth_report", {"groups": {"trial": ["attempt", "absent"]}})
        assert report["groups"]["trial"]["missing_runs"] == ["absent"]
        assert report["summary"]["linked"] == 1
        assert not (path / "unrelated.db").exists()
        config = path / ".agl" / "project.json"
        current = json.loads(config.read_text(encoding="utf-8"))
        config.write_text(json.dumps({**current, "agent_id": "other"}), encoding="utf-8")
        await call("search_skills", {}, expect_error="project")
