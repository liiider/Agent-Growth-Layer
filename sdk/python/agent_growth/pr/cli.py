"""Configure a private local profile and verify one GitHub PR. No GitHub writes."""

import asyncio
import json
import sys
from pathlib import Path

import httpx
from agent_growth.boundary import guarded
from agent_growth.cli import Parser
from agent_growth.project import MAX_REQUEST_SIZE, ProjectError, _plain, parse_object

from .github import Row, discover
from .policy import Proposal, confirm
from .review import Review


def describe(result: Row) -> str:
    if result["status"] != "ready":
        if result.get("changes"):
            return "旧简报已暂停，请按 PR 号重取。已变更的检查有 " + "、".join(result["changes"])
        return "暂停核对。请检查授权、版本和证据后按 PR 号重取。"
    p = result["context"]
    statuses = {"reusable": "可复用", "needs_check": "需补查", "invalidated": "已失效"}
    actions = {"fix": "开发者修复", "review": "复核人查阅", "wait": "等待本轮完成",
               "history": "仅作历史记录", "verify": "开发者补证"}
    state = "材料齐备" if p["complete"] else "材料未齐"
    state += f" {p['coverage']['passed']}/{p['coverage']['required']}"
    lines = [f"{p['repository']} #{p['pr']} · {p['state']} · {state} · 仅供复核",
             f"{p['observed_at']} · {p['role']} · head {p['head']}"]
    for item in p["checks"]:
        status = "明确失败" if item["reason"] == "failure" else statuses[item["status"]]
        link = " · 间接关联" if item.get("binding") == "unique_branch" else ""
        past = " · 上轮通过已失效" if item.get("previous") else ""
        if item.get("workflow_attempt"):
            past += (f" · 工作流第 {item['workflow_attempt']} 轮，"
                     f"作业实际执行于第 {item['attempt']} 轮")
        lines.append(f"{item['workflow']}/{item['job']} · {status} · "
                     f"{item['reason']} · {actions[item['next']]}{link}{past} "
                     f"{item.get('url', '')}".rstrip())
    lines.append(f"run_id {result['run_id']}")
    return "\n".join(lines)


def command(
    argv: list[str] | None = None, *, transport: httpx.BaseTransport | None = None,
    reader: type[Review] = Review,
) -> Row:
    parser = Parser(prog="agl-pr", description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.cwd() / ".agl",
                        help="Host-owned profile directory (default .agl here)")
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("discover", help="Inspect candidates on a known PR")
    scan.add_argument("repository")
    scan.add_argument("subject")
    scan.add_argument("--user-id", type=int, help="Require this GitHub user and AGL_GITHUB_TOKEN")
    scan.add_argument("--guide", help="Pin a root Markdown file to the inspected base")
    approve = commands.add_parser("confirm", help="Activate explicitly reviewed checks once")
    approve.add_argument("revision")
    approve.add_argument("--select", type=int, nargs="+", required=True)
    approve.add_argument("--actor", required=True)
    approve.add_argument("--role", choices=["developer", "reviewer"], required=True)
    approve.add_argument("--workspace", default="default")
    approve.add_argument("--subjects", nargs="+")
    approve.add_argument("--budget", type=int, default=8192)
    commands.add_parser("mcp", help="Start the two read-only MCP tools on stdio")
    commands.add_parser("mcp-config", help="Print MCP host settings without secrets")
    get = commands.add_parser("get", help="Read the current PR evidence")
    get.add_argument("subject")
    get.add_argument("--expand", action="store_true")
    get.add_argument("--summary", action="store_true")
    again = commands.add_parser("recheck", help="Revalidate your own run")
    again.add_argument("run_id")
    again.add_argument("--summary", action="store_true")
    args = parser.parse_args(argv)
    root: Path = args.home.absolute()
    candidate = root / "pr-candidate.json"
    if args.command == "discover":
        proposal = discover(args.repository, args.subject, user=args.user_id, guide=args.guide,
                            transport=transport)
        root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _plain(root.parent, folder=True)
        root.mkdir(mode=0o700, exist_ok=True)
        _plain(root, folder=True)
        try:
            with candidate.open("x", encoding="utf-8") as stream:
                stream.write(proposal.model_dump_json(indent=2))
        except FileExistsError:
            raise ProjectError("Use a fresh --home for a new proposal.") from None
        return dict(repository=proposal.repository, reference=proposal.reference,
                    revision=proposal.revision, workflows=proposal.workflows,
                    unavailable=proposal.unavailable,
                    guide=proposal.guide.model_dump() if proposal.guide else None,
                    candidates=[dict(index=n, **c.model_dump())
                                for n, c in enumerate(proposal.checks, 1)])
    if args.command == "confirm":
        _plain(root, folder=True)
        _plain(candidate)
        with candidate.open("rb") as stream:
            data = parse_object(stream.read(MAX_REQUEST_SIZE + 1).decode())
        proposal = Proposal.model_validate(data)
        if args.revision != proposal.revision:
            raise ProjectError("Proposal changed. Inspect the current candidate.")
        profile = confirm(proposal, args.select, actor=args.actor, role=args.role,
                          subjects=args.subjects, workspace=args.workspace, budget=args.budget)
        try:
            with (root / "pr.json").open("x", encoding="utf-8") as stream:
                stream.write(profile.model_dump_json(indent=2))
        except FileExistsError:
            raise ProjectError("Profile exists. Choose a fresh --home.") from None
        return dict(repository=profile.repository, role=profile.role, checks=len(profile.checks))
    service = reader(root, transport=transport)
    if args.command == "mcp-config":
        return {"mcpServers": {"agl-pr": {
            "command": sys.executable, "args": [
                "-I", "-m", "agent_growth.pr", "--home", str(root), "mcp",
            ],
        }}}
    if args.command == "mcp":
        try:
            from agent_growth.handoff_mcp import serve
        except ImportError:
            raise ProjectError("Install agent-growth-layer[mcp].") from None
        asyncio.run(serve(service))
        return {}
    if args.command == "get":
        result = service.call("get_context", dict(subject=args.subject, expand=args.expand))
    else:
        result = service.call("recheck_context", dict(run_id=args.run_id))
    if args.summary:
        result["summary"] = describe(result)
    return result


def main() -> int:
    code, result = guarded(command)
    if result:
        stream = sys.stderr if sys.argv[-1:] == ["mcp"] else sys.stdout
        value = result.get("summary") or json.dumps(result, ensure_ascii=False, indent=2)
        stream.buffer.write((value + "\n").encode())
    return 1 if result.get("status") == "blocked" else code
