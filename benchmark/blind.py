"""Build answer-free review packets; only reconcile after both ballots have closed."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).with_name("review")
HEADER = [
    "题号", "团队规则", "当前任务", "A", "B", "C",
    "独立判定（A/B/C/信息不足/多解）", "判定依据或缺失条件",
]
AMBIGUOUS = {"信息不足", "多解"}
Record = dict[str, Any]
Index = dict[str, Record]


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def items(cases: list[Record]) -> Index:
    result = {}
    for case in cases:
        for i, probe in enumerate(case["probes"]):
            task = probe["task"]
            key = digest(task)[:10]
            labels = case["actions"] if i < 2 else case["far_actions"]
            options = sorted(labels.values())
            if key in result or len(set(options)) != 3 or set(options) & AMBIGUOUS:
                raise ValueError("Duplicate question or ambiguous options")
            result[key] = {"task": task, "rule": case["correction"], "options": options,
                           "answer": labels[probe["gold"]]}
    if not result:
        raise ValueError("Empty review")
    return result


def packets(index: Index, directory: Path) -> list[Path]:
    paths = []
    for j in range(2):
        path = directory / f"blind-{j+1}.csv"
        with path.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(HEADER)
            for k in sorted(index, key=lambda key: digest(f"{j}/{key}")):
                row = index[k]
                options = sorted(row["options"], key=lambda x: digest(k + x))
                options = options[j:] + options[:j]
                writer.writerow([k, row["rule"], row["task"], *options, "", ""])
        paths.append(path)
    return paths


def parse(path: Path, lines: list[str], expected: Index) -> Index:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != HEADER:
            raise ValueError("Invalid packet header")
        mapping = {}
        for row in reader:
            key, rule, task, a, b, c, answer, reason = row
            entry = expected.get(key)
            if not entry or key in mapping or answer or reason or (
                entry["task"] != task or entry["rule"] != rule
                or entry["options"] != sorted([a, b, c])
            ):
                raise ValueError("Altered, repeated or unblinded question")
            mapping[key] = [a, b, c]
    votes = {}
    for line in lines:
        key, letter, flag, note = line.split("|")
        if (key not in mapping or key in votes or letter not in ({"A", "B", "C"} | AMBIGUOUS)
                or flag not in ("FLAG", "OK") or not note.strip()
                or (letter in AMBIGUOUS and flag != "FLAG")):
            raise ValueError("Missing or invalid judgement")
        choice = letter if letter in AMBIGUOUS else mapping[key]["ABC".index(letter)]
        votes[key] = {"letter": letter, "choice": choice, "flag": flag == "FLAG",
                      "options": mapping[key]}
    if votes.keys() != expected.keys() or mapping.keys() != expected.keys():
        raise ValueError("Incomplete packet or ballot")
    return votes


def assess(ref: Index, panels: list[Index]) -> Record:
    first, second, *extra = panels
    if first.keys() != ref.keys() or second.keys() != ref.keys() or len(extra) > 1:
        raise ValueError("Panel coverage")
    same = unique = matched = 0
    disputed = {}
    for k, entry in ref.items():
        x, y = first[k], second[k]
        if x.get("options") == y.get("options"):
            raise ValueError("Expected independent, reordered packets")
        equal = x["choice"] == y["choice"]
        correct = equal and x["choice"] == entry["answer"]
        same += int(equal)
        unique += int(equal and x["choice"] not in AMBIGUOUS)
        matched += int(correct)
        if not correct or x["flag"] or y["flag"]:
            disputed[k] = [x["choice"], y["choice"]]
    if set(disputed) != (set(extra[0]) if extra else set()):
        raise ValueError("Require a separate blind judgement on every disputed item")
    changes = []
    for k in disputed:
        third = extra[0][k]
        disputed[k].append(third["choice"])
        clean = sum(p[k]["choice"] == ref[k]["answer"] and not p[k]["flag"] for p in panels)
        if clean < 2 or third["flag"] or third["choice"] != ref[k]["answer"]:
            changes.append(k)
    return {"count": len(ref), "same_verdict": same, "same_unique_action": unique,
            "both_match_key": matched, "unflagged": len(ref) - len(disputed),
            "recheck": disputed, "requires_edit": sorted(changes)}


def _panel(version: str, ref: Index) -> Record:
    folder = ROOT / version
    panels = []
    for n in (1, 2, 3):
        directory = ROOT if version == "v2" and n != 3 else folder
        packet = directory / f"blind-{n}.csv"
        votes = folder / f"ai-{n}.psv"
        if n == 3 and not packet.exists() and not votes.exists():
            break
        if n == 3:
            with packet.open(encoding="utf-8-sig") as stream:
                ids = {row[0] for row in list(csv.reader(stream))[1:]}
            subset = {k: v for k, v in ref.items() if k in ids}
        else:
            subset = ref
        panels.append(parse(packet, votes.read_text(encoding="utf8").splitlines(), subset))
    return assess(ref, panels)


def _resolve() -> tuple[list[Record], Index, Index]:
    cases = json.loads((ROOT / "v2.1/bank.json").read_text(encoding="utf8"))
    baseline = items(cases)
    labels = json.loads((ROOT / "v2.1.1/labels.json").read_text(encoding="utf8"))
    for case in cases:
        updates = labels.pop(case["id"], {})
        if updates.keys() - case["far_actions"].keys():
            raise ValueError("Unknown action")
        case["far_actions"].update(updates)
    if labels:
        raise ValueError("Unknown case")
    revised = {k: v for k, v in items(cases).items() if v != baseline[k]}
    return cases, baseline, revised


def reviewed_cases() -> list[Record]:
    cases, ref, revised = _resolve()
    first = _panel("v2.1", ref)
    last = _panel("v2.1.1", revised)
    if set(first["recheck"]) - revised.keys() or last["unflagged"] != len(revised):
        raise ValueError("Unresolved questions in final bank")
    return cases


def review_round(version: str) -> Record:
    if version == "v2":
        from benchmark.calibration import bank

        return _panel(version, items(bank()))
    if version not in {"v2.1", "v2.1.1"}:
        raise ValueError("Unknown review version")
    _, ref, revised = _resolve()
    return _panel(version, ref if version == "v2.1" else revised)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=["v2", "v2.1", "v2.1.1"])
    print(json.dumps(review_round(parser.parse_args().version), indent=2, ensure_ascii=False))
