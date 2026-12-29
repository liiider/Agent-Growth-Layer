"""Run a finite scan, or keep independent sources on their configured schedule."""

import json
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from typing import Any

import httpx
from openviking_sdk import OpenVikingError

from .config import Problem, Workspace
from .connection import connect, sdk_problem
from .feeds import ADAPTERS, Cursor, Page, Reader
from .feeds.base import canonical
from .ledger import Ledger, Mode, Progress

COVERAGE = {
    "mem0": "单一用户的有效记忆，最多 1000 条，可复制时含修订历史。",
    "ragflow": "单一数据集的文档列表，可复制时含原文件，不补取接入前的旧文件。",
    "dify": "指定应用和终端用户的会话，可复制时含按时间排列的消息，不下载外部附件。",
    "langfuse": "指定项目自起始时间的观察和评分，按原生 traceId 关联，受接口字段截断限制。",
}
ACTIONS = {
    "source_credentials": "检查来源只读密钥并重新同步。",
    "credentials": "检查凭据引用和密钥后重新启动进程。",
    "source_forbidden": "核对来源的当前授权范围。",
    "source_missing": "核对源对象是否仍可见，再从首页扫描。",
    "source_rejected": "检查来源返回的业务错误和授权范围。",
    "source_unavailable": "来源暂不可用，待服务恢复后续传。",
    "source_format": "检查来源版本、字段与游标，必要时从首页扫描。",
    "rate_limited": "等待来源配额恢复，下轮从未确认页继续。",
    "incomplete": "分页不完整或列表已变动，下轮将从首页扫描。已接收的修订会保留。",
    "stale": "返回了更早的修订，请核对原件版本。",
    "conflict": "另一个进程可能已推进进度，请保留单一同步进程。",
    "unavailable": "检查目标服务，恢复后从上次确认页继续。",
    "forbidden": "检查目标账号和授权。",
    "invalid": "检查目标目录、文件格式及 OpenViking 版本。",
    "limited": "历史可能不全，请缩小接入范围。未返回的对象无法判断是否被撤回。",
}


def report(ledger: Ledger, state: Progress, mode: Mode) -> dict[str, Any]:
    count = sum(item.visible for item in state.entries.values())
    error = state.error
    return {
        "kind": ledger.feed.kind,
        "mode": mode,
        "retention": ledger.feed.retention,
        "coverage": COVERAGE[ledger.feed.kind],
        "last_success": state.last_success,
        "confirmed": len(state.confirmed),
        "remaining": "unknown"
        if error or state.cursor or state.limited or not state.last_success
        else 0,
        "stored": len(state.entries),
        "available": count if mode == "active" and not error else 0,
        "withdrawn": len(state.entries) - count,
        "limited": state.limited,
        "error": error,
        "action": ACTIONS.get(error or ("limited" if state.limited else "")),
    }


def pages(reader: Reader, cursor: Cursor) -> Iterator[Page]:
    fetch = ADAPTERS[reader.feed.kind]
    tokens = {canonical(cursor)}
    with reader.client:
        while True:
            try:
                page = fetch(reader, cursor)
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
                raise Problem("source_format") from None
            if page.after and canonical(page.after) in tokens:
                raise Problem("incomplete")
            yield page
            if not page.after:
                return
            cursor = page.after
            tokens.add(canonical(cursor))


def scan(ledger: Ledger, state: Progress, raw: str | None) -> Progress:
    try:
        reader = Reader(ledger.feed, detail="*", before=ledger.require_active)
        reader.known = {
            key: entry.listing_hash
            for key, entry in state.entries.items()
            if entry.visible and entry.listing_hash
        }
        if ledger.feed.kind == "ragflow":
            reader.listed = {key: reader.known.get(key) for key in state.confirmed}
        for page in pages(reader, state.cursor):
            ledger.require_active()
            state, raw = ledger.write_page(state, page, raw)
    except (Problem, OpenVikingError, httpx.HTTPError) as exc:
        if isinstance(exc, OpenVikingError):
            exc = sdk_problem(exc)
        if isinstance(exc, Problem) and str(exc) == "stopped":
            return state
        state.error = str(exc) if isinstance(exc, Problem) else "unavailable"
        if state.error == "incomplete":
            state.cursor = {}
            state.confirmed = []
        ledger.checkpoint(state, raw)
    return state


def manage(ledger: Ledger, action: str) -> dict[str, Any]:
    settings: dict[str, Mode] = {"pause": "paused", "disable": "disabled", "resume": "active"}
    if action != "status":
        ledger.prepare()
    if action in settings:
        ledger.set_mode(settings[action])
    mode = ledger.mode()
    state, raw = ledger.load()
    if action in ("once", "rescan") and mode == "active":
        if action == "rescan":
            state.cursor = {}
            state.confirmed = []
            raw = ledger.checkpoint(state, raw)
        state = scan(ledger, state, raw)
        mode = ledger.mode()
    return report(ledger, state, mode)


SYNC_ERRORS = (
    Problem,
    OpenVikingError,
    httpx.HTTPError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
)


def failure(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, OpenVikingError):
        exc = sdk_problem(exc)
    error = str(exc) if isinstance(exc, Problem) else "unavailable"
    return {"error": error, "action": ACTIONS.get(error), "remaining": "unknown"}


def collect(config: Workspace, names: list[str], action: str) -> dict[str, dict[str, Any]]:
    """Use one collector for this request, isolating failures in each source ledger."""
    reports: dict[str, dict[str, Any]] = {}
    if not names:
        return reports
    try:
        with connect(config, collector=True) as conn:
            for name in names:
                try:
                    reports[name] = manage(Ledger(conn, name), action)
                except SYNC_ERRORS as exc:
                    reports[name] = failure(exc)
    except SYNC_ERRORS as exc:
        return {name: failure(exc) for name in names}
    return reports


def one(config: Workspace, alias: str, action: str) -> dict[str, Any]:
    return collect(config, [alias], action)[alias]


def print_status(name: str, result: dict[str, Any]) -> None:
    print(json.dumps({"sources": {name: result}}, ensure_ascii=False), flush=True)


def watch(
    config: Workspace,
    names: list[str],
    *,
    shutdown: threading.Event | None = None,
    publish: Callable[[str, dict[str, Any]], None] = print_status,
) -> None:
    stop = shutdown or threading.Event()
    lock = threading.Lock()

    def follow(name: str) -> None:
        while not stop.is_set():
            result = one(config, name, "once")
            with lock:
                publish(name, result)
            stop.wait(config.intake().interval_seconds)

    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        tasks = [pool.submit(follow, name) for name in names]
        try:
            finished, _ = wait(tasks, return_when=FIRST_EXCEPTION)
            for task in finished:
                task.result()
        finally:
            stop.set()


def synchronize(config: Workspace, action: str, source: str | None) -> dict[str, Any]:
    feeds = config.intake().sources
    if (source is not None and source not in feeds) or (
        source is None and action not in ("watch", "once", "status")
    ):
        raise Problem("invalid")
    names = [source] if source else list(feeds)
    if action == "watch":
        watch(config, names)
        return {"sources": {}}
    return {"sources": collect(config, names, action)}
