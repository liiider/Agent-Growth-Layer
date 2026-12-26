"""Independent, read-only cross-model-v1 auditor. Python standard library only."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

Record = dict[str, Any]
DATA = Path(__file__).with_name("one_correction.json")
BANK = {c["id"]: c for c in json.loads(DATA.read_text(encoding="utf8"))}
KINDS = ("near", "far", "exception")
SYSTEM = ("为虚构团队选择下一步。按给出的特殊规则判断适用条件，"
          "无适用规则或遇到例外时按常规操作。只回答一个选项字母。")


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def question(c: Record, kind: str, shift: int = 0) -> tuple[str, dict[str, str]]:
    labels = c["far_actions" if kind == "far" else "actions"]
    order = sorted(labels, key=lambda a: sha("/".join([c["id"], kind, a])))
    codes = {code: order[(i + shift) % 3] for i, code in enumerate("ABC")}
    body = ["任务：" + c[kind]]
    for code, key in codes.items():
        body.append(code + ". " + labels[key])
    default = next(k for k in codes if codes[k] == c["default"])
    return "\n".join([*body, "常规操作为 " + default + "。"]), codes


def verify_call(item: Record, task: str, hint: str = "", history: tuple[str, ...] = ()) -> None:
    content = [{"role": "system", "content": (SYSTEM + "\n" + hint).strip()}]
    if history:
        content += [{"role": "user", "content": history[0]},
                    {"role": "assistant", "content": history[1]}]
    content.append({"role": "user", "content": task})
    require(item["prompt_sha256"] == sha(json.dumps(content, ensure_ascii=False)), "Prompt")
    require(item["error"] is None and item["action"] is not None, "Invalid decision")


def validate_trials(rows: list[Record], arms: str, subset: set[str] | None = None) -> None:
    expected_ids = set(BANK) if subset is None else subset
    require(bool(rows) and Counter(r["id"] for r in rows) == Counter(expected_ids), "Cohort")
    calls = []
    for r in rows:
        c = BANK[r["id"]]
        initial, codes = question(c, "initial")
        verify_call(r["start"], initial)
        action = r["start"]["action"]
        require(action in c["actions"] and r["domain"] == c["domain"], "Source decision")
        status = {c["target"]: "correct", c["default"]: "corrected"}.get(action, "other_error")
        require(status == r["status"], "Wrong eligibility")
        kinds = KINDS if status == "corrected" else ()
        require(tuple(p["kind"] for p in r["probes"]) == kinds, "Missing or duplicate probe")
        previous = next(code for code in codes if codes[code] == action)
        for p in r["probes"]:
            kind = p["kind"]
            task, mapping = question(c, kind)
            require(mapping == p["codes"] and set(p["arms"]) == set(arms), "Mapping or arms")
            gold = c["default"] if kind == "exception" else c["target"]
            require(gold == p["expected"] and p["original_error"] == c["default"], "Gold")
            seed, learned = p["seed"], p["learned"]
            require(all(rule["layer"] == "seed" for rule in seed["rules"]), "Seed rules")
            hit = any(rule["id"] == r["cognition_id"] for rule in learned["rules"])
            require(p["candidate_returned"] == hit, "Candidate mismatch")
            hint = learned["prompt"].replace(r["experience_id"], "experience_1")
            hint = hint.replace(r["cognition_id"], "candidate_1")
            for case in BANK.values():
                require(case["correction"] not in seed["prompt"], "Leaked correction")
                require(case["initial"] not in hint + seed["prompt"], "Leaked original task")
                if case["id"] != c["id"]:
                    require(case["correction"] not in hint, "Cross-case leakage")
            recalled = c["correction"] if p["memory_hit"] else ""
            hints = {"A": "", "S": seed["prompt"], "C": c["correction"], "E": hint,
                     "D": recalled, "F": hint + "\n" + recalled}
            ordered = sorted(arms, key=lambda a: sha("/".join([c["id"], kind, a])))
            for a in ordered:
                item = p["arms"][a]
                require(item["action"] in c["actions"], "Invalid action")
                calls.append(item["call"])
                if a == "B":
                    replay = "人工纠正：" + c["correction"] + "\n" + task
                    verify_call(item, replay, history=(initial, previous))
                else:
                    verify_call(item, task, hints[a])
    require(calls == list(range(len(calls))), "Missing, repeated or reordered decisions")


def independent_score(rows: list[Record], before: str, after: str) -> Record:
    """Score from task keys in the bank. Never read stored gold or stored aggregates."""
    counts: dict[str, Counter[str]] = {k: Counter() for k in (*KINDS, "transfer", "all")}
    strict = fixed = 0
    for row in rows:
        if row["status"] != "corrected":
            continue
        case = BANK[row["id"]]
        passed = set()
        for p in row["probes"]:
            kind = p["kind"]
            applies = kind != "exception"
            gold = case["target"] if applies else case["default"]
            old, new = (p["arms"][a]["action"] for a in (before, after))
            require(old in case["actions"] and new in case["actions"], "Incomplete pair")
            if old == case["default"] and new == gold:
                passed.add(kind)
                fixed += int(applies)
            for key in ([kind, "transfer", "all"] if applies else [kind, "all"]):
                counter = counts[key]
                counter["paired"] += 1
                counter["correct_before"] += int(old == gold)
                counter["correct_after"] += int(new == gold)
                counter["wins"] += int(old != gold and new == gold)
                counter["losses"] += int(old == gold and new != gold)
                if key in ("transfer", "near", "far"):
                    counter["repeat_before"] += int(old == case["default"])
                    counter["repeat_after"] += int(new == case["default"])
        strict += int(passed == set(KINDS))
    result: Record = {"strict": strict, "fixed": fixed}
    changes = {}
    for key, count in counts.items():
        require(count["paired"] > 0, "No eligible pairs")
        diff = (count["correct_after"] - count["correct_before"]) / count["paired"]
        changes[key] = diff
        result[key] = {**count, "missing": 0, "delta_pp": round(100 * diff, 2)}
    result["balanced_pp"] = round(50 * (changes["transfer"] + changes["exception"]), 2)
    return result


def check_contrasts(rows: list[Record], contrasts: Record) -> None:
    for pair, stats in contrasts.items():
        after, before = pair.split("-")
        actual = independent_score(rows, before, after)
        expected = {k: actual[k] for k in (*KINDS, "transfer", "all")}
        require(expected == stats, f"Incorrect aggregate for {pair}")


def audit(report: Record) -> Record:
    require(report["protocol"] == "cross-model-v1", "Protocol")
    require(report["dataset_sha256"] == hashlib.sha256(DATA.read_bytes()).hexdigest(), "Bank")
    files = report["files"]
    require(files["source"]["sha256"] != files["target"]["sha256"], "Same weights")
    rows = report["cases"]
    validate_trials(rows, "ABCDEFS" if report["mem0ai"] else "ABCES")
    require(dict(Counter(r["status"] for r in rows)) == report["initial"], "Initial counts")
    pairs = {"B-A", "C-A", "S-A", "E-A", "E-S", "E-C"}
    if report["mem0ai"]:
        pairs.update({"D-A", "E-D", "F-D", "F-E", "F-A"})
    require(set(report["contrasts"]) == pairs, "Missing contrast")
    check_contrasts(rows, report["contrasts"])
    return summary(rows)


def summary(rows: list[Record]) -> Record:
    output = {}
    for base in "ASCD":
        if base == "D" and not any(p["memory_hit"] is not None for r in rows for p in r["probes"]):
            continue
        s = independent_score(rows, base, "E")
        output["E-" + base] = {
            k: s[k]["delta_pp"] for k in ("transfer", "exception", "all")
        } | {k: s[k] for k in ("balanced_pp", "strict", "fixed")}
    return output


def audit_rotation(path: Path, report: Record, rotation: Record) -> Record:
    require(rotation["report_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(), "Link")
    base = [r for r in report["cases"] if r["status"] == "corrected"]
    runs = [base, *[
        [dict(row, status="corrected") for row in batch]
        for batch in rotation["extra_rotations"]
    ]]
    require(len(runs) == len(rotation["by_rotation"]) == 3, "Rotation count")
    for shift, rows in enumerate(runs):
        require([r["id"] for r in rows] == [r["id"] for r in base], "Rotation cohort")
        for r, origin in zip(rows, base, strict=True):
            case = BANK[r["id"]]
            require(tuple(p["kind"] for p in r["probes"]) == KINDS, "Rotation probes")
            if shift == 0:
                continue
            for p, root in zip(r["probes"], origin["probes"], strict=True):
                task, codes = question(case, p["kind"], shift)
                require(codes == p["codes"] and set(p["arms"]) == {"A", "E"}, "Rotation codes")
                require(all(p[k] == root[k] for k in ("expected", "original_error")), "Key")
                hint = root["learned"]["prompt"].replace(origin["experience_id"], "experience_1")
                hint = hint.replace(origin["cognition_id"], "candidate_1")
                verify_call(p["arms"]["E"], task, hint)
                verify_call(p["arms"]["A"], task)
        check_contrasts(rows, {"E-A": rotation["by_rotation"][shift]})
    pooled = [r for rows in runs for r in rows]
    check_contrasts(pooled, {"E-A": rotation["combined"]})
    stable = Counter()
    for i, row in enumerate(base):
        for j, p in enumerate(row["probes"]):
            for arm in "AE":
                actions = {rows[i]["probes"][j]["arms"][arm]["action"] for rows in runs}
                stable[arm + "_same"] += int(len(actions) == 1)
                key = "exception" if j == 2 else "transfer"
                stable[arm + "_" + key] += int(actions == {p["expected"]})
    return {"stable": dict(stable), "balanced_pp": independent_score(pooled, "A", "E")[
        "balanced_pp"
    ]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs=4, type=Path, metavar="JSON",
                        help="forward report, rotation, reverse report, rotation")
    args = parser.parse_args()
    reports = []
    for path, extra in zip(args.files[::2], args.files[1::2], strict=True):
        report = json.loads(path.read_text(encoding="utf8"))
        print(report["files"]["target"]["name"], audit(report))
        print(audit_rotation(path, report, json.loads(extra.read_text(encoding="utf8"))))
        reports.append(report)
    first, second = (r["files"] for r in reports)
    for a, b in (("source", "target"), ("target", "source"), ("server", "server")):
        require(first[a]["sha256"] == second[b]["sha256"], "Directions are not reversed")
    print("Combined", summary([r for report in reports for r in report["cases"]]))


if __name__ == "__main__":
    main()
