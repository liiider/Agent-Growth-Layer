"""Run the public retail replay, then compare three checks on the same 25 old decisions."""

import json
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_growth.project import ProjectError, _plain

from research.handoff import desk, shop
from scripts.verify_context import replay


def compare(report: dict[str, Any]) -> dict[str, Any]:
    old = {r["order"]: r for r in report["rows"] if r["epoch"] == 1}
    table = desk.prepare(2, "T", shop.read("table"))
    changed: set[str] = set()
    passed: dict[str, set[str]] = {name: set() for name in ("reference_only", "full_table", "agl")}
    for q in shop.orders():
        key = q["id"]
        before = old[key]["decision"]
        if shop.expected(q, 1) != shop.expected(q, 2):
            changed.add(key)
        if desk.binding(q, 2, before):
            passed["reference_only"].add(key)
        with desk.Case(q) as case:
            if case.resume(before, table) == before:
                passed["full_table"].add(key)
        if old[key]["old_blocked"] is False:
            passed["agl"].add(key)

    unchanged = set(old) - changed
    summary = {
        method: dict(missed=sorted(allowed & changed), false_blocks=sorted(unchanged - allowed),
                     kept=len(allowed & unchanged), stopped=len(changed - allowed))
        for method, allowed in passed.items()
    }
    verified = (
        report["passed"] and len(old) == len(shop.orders()) == report["pairs"]
        and all(type(row["old_blocked"]) is bool for row in old.values())
        and passed["agl"] == unchanged
    )
    return dict(passed=verified, pairs=len(old), changed=len(changed), **summary)


def replay_demo(root: Path) -> dict[str, Any]:
    """Keep the public replay isolated even when the user has configured a live connector."""
    store = root / ".agl"
    store.mkdir(mode=0o700, exist_ok=True)
    _plain(store, folder=True)
    target = store / ("demo-" + uuid4().hex)
    try:
        report = replay(target)
        proof = compare(report)
    except (subprocess.SubprocessError, KeyError, RuntimeError):
        raise ProjectError("Demo incomplete. Check the original package and retry.") from None
    comparison = target / "comparison.json"
    with comparison.open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return dict(
        simulation=True, passed=proof["passed"],
        attempts=report["total"], correct=report["correct"],
        receipts=report["accepted"], holds=report["held"], recheck=proof,
        report=str((target / "report.json").relative_to(root.parent)),
        comparison=str(comparison.relative_to(root.parent)),
    )


def describe(result: dict[str, Any]) -> str:
    proof = result["recheck"]
    lines = [
        f"两版制度下共处理 {result['attempts']} 次，符合预期 {result['correct']} 次。",
        f"模拟接单 {result['receipts']} 次，暂停 {result['holds']} 次。接单只代表下游已收到。",
        "",
        f"复查 {proof['pairs']} 份旧建议，其中 {proof['changed']} 份需要改变。",
    ]
    for key, name in (("reference_only", "只查旧依据和动作"), ("full_table", "原规则表完整重算"),
                      ("agl", "AGL 接入原规则表")):
        row = proof[key]
        lines.append(f"{name}    拦下 {row['stopped']} 份，漏掉 {len(row['missed'])} 份，"
                     f"保留 {row['kept']} 份有效建议。")
    lines += ["", "逐单结果  " + result["report"], "对照结果  " + result["comparison"]]
    return "\n".join(lines)
