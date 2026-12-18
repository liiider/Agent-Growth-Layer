"""Recompute cross-model results from individual decisions, including shared cohorts."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.growth import DATA, load_cases
from benchmark.local_models import fingerprint
from benchmark.transfer import KINDS, Record, compare, validate_models

NAMES = {"A": "无历史", "B": "回放历史", "C": "直接纠正", "D": "Mem0",
         "S": "仅基础指导", "E": "AGL", "F": "Mem0 + AGL"}


def effects(rows: list[Record], before: str, after: str) -> Record:
    result = compare(rows, before, after)
    fixed = strict = 0
    eligible = [r for r in rows if r["status"] == "corrected"]
    for row in eligible:
        passed = 0
        for p in row["probes"]:
            old, new = (p["arms"][a]["action"] for a in (before, after))
            if old == p["original_error"] and new == p["expected"]:
                passed += 1
                fixed += int(p["kind"] != "exception")
        strict += int(passed == 3)
    deltas = [
        compare(eligible[:i] + eligible[i + 1:], before, after)["transfer"]["delta_pp"]
        for i in range(len(eligible))
    ]
    valid = [d for d in deltas if d is not None]
    spread = (min(valid), max(valid)) if valid else None
    result.update(fixed=fixed, strict=strict, leave_one_out=spread)
    return result


def pp(value: float | None) -> str:
    return "—" if value is None else f"{value:+.1f}"


def fraction(score: Record) -> str:
    return f"{score['correct_after']}/{score['paired']}" if score["paired"] else "—"


def direction(report: Record) -> str:
    files = report["files"]
    return " → ".join(Path(files[k]["name"]).stem for k in ("source", "target"))


def validate(report: Record) -> None:
    if report["protocol"] != "cross-model-v1" or report["dataset_sha256"] != fingerprint(DATA):
        raise ValueError("Incompatible protocol or dataset")
    files = report["files"]
    validate_models(files["source"]["sha256"], files["target"]["sha256"])
    arms = set("ABCDEFS" if report["mem0ai"] else "ABCES")
    cases = {c.id: c for c in load_cases()}
    seen = set()
    for row in report["cases"]:
        case = cases[row["id"]]
        if case.id in seen:
            raise ValueError("Duplicate case")
        seen.add(case.id)
        kinds = KINDS if row["status"] == "corrected" else ()
        if tuple(p["kind"] for p in row["probes"]) != kinds:
            raise ValueError("Missing or unexpected probe")
        for p in row["probes"]:
            expected = case.default if p["kind"] == "exception" else case.target
            if p["original_error"] != case.default or p["expected"] != expected:
                raise ValueError("Inconsistent answer key")
            if set(p["arms"]) != arms:
                raise ValueError("Missing or unexpected arm")
            for item in p["arms"].values():
                if item["action"] is not None and item["action"] not in case.actions:
                    raise ValueError("Unknown action")


def detail(report: Record) -> list[str]:
    rows = report["cases"]
    counts = Counter(row["status"] for row in rows)
    probes = [p for row in rows for p in row["probes"]]
    missing = sum(d["action"] is None for p in probes for d in p["arms"].values())
    hits = sum(p["candidate_returned"] for p in probes)
    lines = [
        f"## {direction(report)}", "",
        f"首题共 {len(rows)} 组，触发纠正 {counts['corrected']} 组，"
        f"直接答对 {counts['correct']} 组，其他错误 {counts['other_error']} 组，"
        f"无效 {counts['invalid']} 组。复测无效输出 {missing} 次。"
        f"AGL 返回对应候选规则 {hits}/{len(probes)} 次。",
        "",
    ]
    if report["mem0ai"]:
        recalled = [p for p in probes if p["memory_hit"]]
        identical = [p for p in recalled if p["arms"]["C"]["prompt_sha256"]
                     == p["arms"]["D"]["prompt_sha256"]]
        disagree = sum(p["arms"]["C"]["action"] != p["arms"]["D"]["action"] for p in identical)
        lines += [f"Mem0 原文命中 {len(recalled)}/{len(probes)} 次。C 和 D 的输入相同"
                  f" {len(identical)} 次，其中选择不同 {disagree} 次。", ""]
    lines += [
        "| 组别 | 近迁移 | 远迁移 | 迁移合计 | 同错复发 | 例外正确 | 全部正确题数 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    arms = [a for a in NAMES if report["mem0ai"] or a not in "DF"]
    for arm in arms:
        s = compare(rows, arm, arm)
        t = s["transfer"]
        lines.append(f"| {arm} {NAMES[arm]} | {fraction(s['near'])} | {fraction(s['far'])} | "
                     f"{fraction(t)} | {t['repeat_after']} | {fraction(s['exception'])} | "
                     f"{fraction(s['all'])} |")
    lines += ["", "| 差值 | 迁移配对 | 改对 / 退步 | 原错修复 | 迁移变化 | 例外变化 | 全部变化 |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for a, b in ("EA", "ES", "EC", "ED", "FD", "FE", "BA", "CA", "SA", "DA", "FA"):
        if a not in arms or b not in arms:
            continue
        score = effects(rows, b, a)
        t = score["transfer"]
        repaired = f"{score['fixed']}/{t['repeat_before']}" if t["repeat_before"] else "—"
        lines.append(f"| {a}-{b} | {t['paired']} | {t['wins']} / {t['losses']} | {repaired} | "
                     f"{pp(t['delta_pp'])} | {pp(score['exception']['delta_pp'])} | "
                     f"{pp(score['all']['delta_pp'])} |")
    lines.append("")
    for baseline in "AS":
        score = effects(rows, baseline, "E")
        spread = score["leave_one_out"]
        t = score["exception"]
        statement = (f"E-{baseline} 的严格通过组数为 {score['strict']}/{counts['corrected']}，"
                     f"原本正确的 {t['correct_before']} 道例外题中有 {t['losses']} 道退步。")
        if spread:
            statement += (f"每次去掉一条规则，迁移变化范围为 {pp(spread[0])} "
                          f"至 {pp(spread[1])} 个百分点。")
        lines += [statement, ""]
    lines += ["| 规则 | 首题状态 | " + " | ".join(arms) + " |", "|---|---|" + "---|" * len(arms)]
    for row in rows:
        def mark(p: Record, arm: str) -> str:
            action = p["arms"][arm]["action"]
            if action is None:
                return "?"
            if action == p["expected"]:
                return "✓"
            return "复" if action == p["original_error"] else "×"

        values = ["".join(mark(p, arm) for p in row["probes"]) or "—" for arm in arms]
        lines.append(f"| {row['id']} | {row['status']} | " + " | ".join(values) + " |")
    return lines + [""]


def render(reports: list[Record]) -> str:
    if len(reports) not in (1, 2):
        raise ValueError("Supply one or two reports")
    for report in reports:
        validate(report)
    lines = [
        "# 一次纠正的跨模型实测", "",
        "方向按出错模型 → 接收模型排列。详见[实验协议与复现步骤](TRANSFER.md)。", "",
        "变化均为配对正确率差，单位为百分点。迁移合计只含近、远两题，全部包含例外。"
        "严格通过要求两道迁移题都从原错改对，例外前后均答对。逐组符号依次代表近、远、例外，"
        "✓ 为正确，复为原错复发，× 为其他错误，? 为无效。破折号表示无分母或未测试。", "",
    ]
    if len(reports) == 2:
        left, right = (r["files"] for r in reports)
        if any(left[a]["sha256"] != right[b]["sha256"]
               for a, b in (("source", "target"), ("target", "source"))):
            raise ValueError("Expected reverse model directions")
        shared = set.intersection(*[
            {r["id"] for r in report["cases"] if r["status"] == "corrected"}
            for report in reports
        ])
        lines += [f"两个方向共同触发纠正的规则数为 {len(shared)}。"
                  "下表只看这些规则，后文列出各方向全部样本。",
                  "", "| 方向 | 迁移题数 | E-A 迁移变化 | E-S 迁移变化 | E-A 例外变化 |",
                  "|---|---:|---:|---:|---:|"]
        for report in reports:
            subset = [r for r in report["cases"] if r["id"] in shared]
            a = compare(subset, "A", "E")
            s = compare(subset, "S", "E")
            lines.append(f"| {direction(report)} | {a['transfer']['paired']} | "
                         f"{pp(a['transfer']['delta_pp'])} | {pp(s['transfer']['delta_pp'])} | "
                         f"{pp(a['exception']['delta_pp'])} |")
        lines.append("")
    for report in reports:
        lines.extend(detail(report))
    lines += ["## 复核用 SHA-256", "", f"- 题库 \x60{fingerprint(DATA)}\x60"]
    seen = set()
    for report in reports:
        for item in report["files"].values():
            if item["sha256"] not in seen:
                lines.append(f"- {item['name']} \x60{item['sha256']}\x60")
                seen.add(item["sha256"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    text = render([json.loads(p.read_text(encoding="utf8")) for p in args.reports])
    if args.out:
        with args.out.open("x", encoding="utf8") as stream:
            stream.write(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
