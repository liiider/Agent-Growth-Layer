"""Run the offline proof or connect an Agent to one operator-configured source."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from agent_growth.boundary import guarded
from agent_growth.cli import Parser
from agent_growth.project import ProjectError

from .gateway import Gateway

ROOT = Path(__file__).resolve().parent


def command() -> dict[str, Any]:
    app = Parser(prog="python -m starter", description=__doc__)
    commands = app.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Replay the bundled fictional workflow offline")
    demo.add_argument("--summary", action="store_true", help="Print a Chinese summary")
    commands.add_parser("doctor", help="Probe the first allowed order without printing content")
    commands.add_parser("mcp", help="Serve read-only tools on stdio")
    commands.add_parser("mcp-config", help="Print local MCP client settings")
    get = commands.add_parser("get", help="Read a fresh step")
    get.add_argument("subject")
    get.add_argument("--expand", action="store_true")
    commands.add_parser("recheck", help="Revalidate a previous step").add_argument("run_id")
    args = app.parse_args()
    if args.command == "demo":
        from .demo import describe, replay_demo
        result = replay_demo(ROOT)
        if args.summary:
            return dict(summary=describe(result), passed=result["passed"])
        return result
    if args.command == "mcp-config":
        return {"mcpServers": {"agl-context": {
            "command": sys.executable, "args": ["-B", "-m", "starter", "mcp"],
            "cwd": str(ROOT.parent),
        }}}
    gateway = Gateway(ROOT)
    if args.command == "mcp":
        try:
            from .mcp import serve
        except ImportError:
            raise ProjectError("Install agent-growth-layer[mcp] or use the offline kit.") from None
        asyncio.run(serve(gateway))
        return {}
    if args.command == "doctor":
        profile = gateway.source.profile
        result = gateway.call("get_context", {"subject": profile.subjects[0]})
        return dict(status=result["status"], source=profile.source, subjects=len(profile.subjects),
                    mode="read-only", issues=result.get("issues", []))
    if args.command == "get":
        return gateway.call("get_context", dict(subject=args.subject, expand=args.expand))
    return gateway.call("recheck_context", {"run_id": args.run_id})


def main() -> int:
    code, payload = guarded(command)
    if payload:
        stream = sys.stderr if sys.argv[1:2] == ["mcp"] else sys.stdout
        text = payload.get("summary") or json.dumps(payload, ensure_ascii=False, indent=2)
        stream.buffer.write((text + "\n").encode())
    if payload.get("passed") is False or payload.get("status") == "blocked":
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
