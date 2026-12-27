"""Command-line entry point for a trusted host with one member's key."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from openviking_sdk import OpenVikingError

from .catalog import SCOPES, doctor, listing, open_item
from .config import Problem, Workspace
from .connection import connect, sdk_problem
from .inbox import browse
from .intake import synchronize
from .records import Source, save
from .server.config import SetupError

MESSAGES = {
    "studio_missing": "请安装带管理界面的安装包，或按部署文档先构建 web-studio。",
    "invalid": "请检查配置、相对路径、原件链接、版本和 UTF-8 文件。",
    "credentials": "个人密钥缺失或失效，请检查凭据引用。",
    "forbidden": "当前身份或共享授权范围不符合工作区设置。",
    "not_visible": "当前范围内找不到可见记录。",
    "conflict": "版本冲突，请先打开当前记录核对。",
    "unavailable": "无法确认服务响应。写入结果不明时，请先重新打开记录。",
}


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="按当前成员权限管理 OpenViking 工作区")
    cli.add_argument(
        "--config", type=Path, help="管理员提供的配置，默认读取 AGL_WORKSPACE 指定的绝对路径"
    )
    commands = cli.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("serve", "启动工作区管理界面和按来源同步的服务"),
        ("demo", "体验内置示例工作区，无需配置服务或密钥"),
    ):
        server = commands.add_parser(command, help=help_text)
        server.add_argument("--host", default="127.0.0.1")
        server.add_argument("--port", type=int, default=8765)
    commands.add_parser("doctor", help="检查身份、可读范围和写入授权，不写入")
    ls = commands.add_parser("list", help="列出当前目录或会话")
    ls.add_argument("scope", choices=SCOPES)
    ls.add_argument("path", nargs="?", default="")
    ls.add_argument("--offset", type=int, default=0)
    show = commands.add_parser("open", help="按 list 返回的相对路径或会话编号打开")
    show.add_argument("scope", choices=SCOPES)
    show.add_argument("path")
    show.add_argument("--archive", help="打开指定会话存档")
    put = commands.add_parser("save", help="把已获准共享的资料保存或更新到配置目录")
    put.add_argument("source", help="来源实例代号")
    put.add_argument("object_id", help="来源中的稳定对象代号")
    put.add_argument("--version", type=int, required=True, help="递增的源版本号")
    put.add_argument("--original", required=True, help="不含凭据的 HTTPS 原件链接")
    put.add_argument("--updated-at", help="带时区的源更新时间")
    mode = put.add_mutually_exclusive_group(required=True)
    mode.add_argument("--file", type=Path, help="已获准复制到该共享目录的 UTF-8 文件")
    mode.add_argument("--reference-only", action="store_true", help="仅登记已获准共享的引用")
    sync = commands.add_parser("sync", help="管理已配置来源，watch 持续接收，once 同步一轮")
    sync.add_argument(
        "action", choices=("status", "once", "watch", "pause", "resume", "disable", "rescan")
    )
    sync.add_argument("source", nargs="?", help="来源代号，暂停、恢复、停用和重新扫描时必填")
    inbox = commands.add_parser("inbox", help="列出当前有权访问的来源记录")
    inbox.add_argument("--source")
    inbox.add_argument("--agent", help="只列出关联到该 Agent 的可见记录")
    inbox.add_argument("--trace")
    detail = commands.add_parser("show", help="打开来源原件的当前副本或已获准保存的引用")
    detail.add_argument("source")
    detail.add_argument("key", help="inbox 给出的 key")
    detail.add_argument("--agent", help="只在指定的 Agent 视图中打开记录")
    return cli


def workspace_path(args: argparse.Namespace) -> Path:
    path: Path | None = args.config
    if path is None:
        path = Path(os.environ.get("AGL_WORKSPACE", ""))
        if not path.is_absolute():
            raise Problem("invalid")
    return path


def execute(args: argparse.Namespace) -> dict[str, Any]:
    if args.command in ("serve", "demo"):
        import uvicorn

        from .server import app, demo

        if not 1 <= args.port <= 65535:
            raise Problem("invalid")
        if args.command == "demo":
            server = demo.create_app()
        else:
            if not (app.STATIC / "index.html").is_file():
                raise Problem("studio_missing")
            origin = os.environ.get("AGL_ORIGIN", f"http://127.0.0.1:{args.port}")
            server = app.create_app(workspace_path(args), origin=origin)
        uvicorn.run(server, host=args.host, port=args.port, proxy_headers=False, access_log=False)
        return {}
    config = Workspace.model_validate_json(workspace_path(args).read_bytes())
    if args.command == "sync":
        return synchronize(config, args.action, args.source)
    with connect(config) as conn:
        if args.command == "inbox":
            return browse(conn, source=args.source, agent=args.agent, trace=args.trace)
        if args.command == "show":
            return browse(conn, source=args.source, key=args.key, agent=args.agent)
        if args.command == "doctor":
            return doctor(conn)
        if args.command == "list":
            return listing(conn, args.scope, args.path, args.offset)
        if args.command == "open":
            return open_item(conn, args.scope, args.path, args.archive)
        source = Source(
            source=args.source,
            object_id=args.object_id,
            version=args.version,
            original=args.original,
            updated_at=args.updated_at,
        )
        return save(conn, source, args.file)


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        result = execute(args)
    except KeyboardInterrupt:
        return 130
    except SetupError as exc:
        message = f"请检查以下部署设置 / Check the settings listed here — {exc}"
        report = {"error": "invalid", "message": message}
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 1
    except Problem as exc:
        code = str(exc)
    except OpenVikingError as exc:
        code = str(sdk_problem(exc))
    except (httpx.HTTPError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        code = "unavailable"
    except (OSError, ValueError):
        code = "invalid"
    else:
        if args.command in ("serve", "demo"):
            return 0
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.command == "sync":
            return int(
                any(
                    "mode" not in source
                    or (
                        args.action in ("once", "rescan")
                        and source["error"]
                        and source["mode"] == "active"
                    )
                    for source in result["sources"].values()
                )
            )
        if args.command == "doctor" and any(
            value in ("forbidden", "not_visible")
            for value in [*result["scopes"].values(), result["write"]]
        ):
            return 1
        return 0
    print(
        json.dumps({"error": code, "message": MESSAGES[code]}, ensure_ascii=False), file=sys.stderr
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
