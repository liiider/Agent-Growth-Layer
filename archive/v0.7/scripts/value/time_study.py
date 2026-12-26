"""Reattach conversation timestamps without changing the benchmark or the ranked passages."""

import argparse
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from benchmark.datasets import FILES, batches
from benchmark.protocol import check, hash_value
from scripts.value.answer_sources import _answers, excerpt, identity
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.robustness import reproduce
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

NAME = "locomo"
ARMS = "TRHDWSP"
RESERVED = set(sorted(range(10), key=lambda i: hash_value(["clock-seed", i]))[:2])
SIZES = {True: 160, False: 80}
MONTHS = ("January February March April May June July August September October November December"
          .split())
NUMBERS = {v.lower(): n for n, name in enumerate(MONTHS, 1) for v in (name, name[:3])}
NUMBERS["sept"] = 9
STAMP = re.compile(r"((?:0?[1-9]|1[0-2]):[0-5][0-9] [ap]m on )(\d\d? [a-z]+, \d{4})", re.I)
RELATIVE = {"yesterday": -1, "today": 0, "tomorrow": 1}


def calendar_day(value: str) -> date | None:
    text = value.strip().lower().removesuffix(".")
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return date.fromisoformat(text)
        if re.fullmatch(r"[a-z]+\.? [0-9]{1,2},? [0-9]{4}", text):
            month, day, year = text.replace(",", "").split()
        elif re.fullmatch(r"[0-9]{1,2} [a-z]+\.?,? [0-9]{4}", text):
            day, month, year = text.replace(",", "").split()
        else:
            return None
        return date(int(year), NUMBERS[month.removesuffix(".")], int(day))
    except (ValueError, KeyError):
        return None  # Keep malformed or incomplete dates under the original strict grading.


def _stamp(raw: str) -> tuple[str, date]:
    match = STAMP.fullmatch(raw)
    if match and (day := calendar_day(match[2])):
        return match[1], day
    raise ValueError("Missing or invalid message timestamp")


def bind(conversation: Row, docs: list[str]) -> list[str]:
    dates = []
    for key, session in conversation.items():
        if not key.startswith("session_") or not isinstance(session, list):
            continue
        stamp = conversation.get(f"{key}_date_time")
        if not isinstance(stamp, str):
            raise ValueError("Missing timestamp")
        _stamp(stamp)
        for turn in session:
            text = f"{turn['speaker']}: {turn['text']}"
            check(len(dates) < len(docs) and text == docs[len(dates)], "Turn changed")
            dates.append(stamp)
    check(len(dates) == len(docs), "Missing turns")
    return dates


def _day(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def decorate(stamp: str, body: str, arm: str) -> str:
    check(arm in set(ARMS), "Unknown time treatment")
    if arm == "T":
        return body
    prefix, day = _stamp(stamp)
    if arm == "W":
        day += timedelta(days=7)
        stamp = f"{prefix}{day.day} {MONTHS[day.month - 1]}, {day.year}"
    tags = [f"Recorded {stamp}"]
    if arm in "DWSP":
        terms = set(re.findall("[a-z]+", body.partition(":")[2].lower()))
        for word, delta in RELATIVE.items():
            if word in terms:
                tags.append(f"{word} = {_day(day + timedelta(days=delta))}")
    return "[" + " | ".join(tags) + "] " + body


def choose(records: list[Row], reserved: list[Row]) -> list[Row]:
    for r in records:
        check(all(re.fullmatch("[a-f0-9]{64}", r[k]) for k in ("question", "id"))
              and type(r["when"]) is bool and type(r["group"]) is int
              and 0 <= r["group"] < 10, "Unexpected question metadata")
    order = sorted(range(len(records)), key=lambda i: records[i]["id"])
    check(len({r["id"] for r in records}) == len(records) and len(reserved) == 200
          and reserved == [{"index": i, "id": records[i]["id"]} for i in order[:200]],
          "Wrong reserved questions")
    used = {records[i]["question"] for i in order[:200]}
    selected = []
    counts: Counter[bool] = Counter()
    for index in order[200:]:
        row = records[index]
        when = row["when"]
        if row["question"] in used or row["group"] in RESERVED or counts[when] >= SIZES[when]:
            continue
        selected.append({"index": index, **row})
        counts[when] += 1
        used.add(row["question"])
    check(counts == SIZES, "Insufficient eligible questions")
    return selected


def replay(data: Row, ranking: Row, first: Row, second: Row) -> Row:
    check(data["protocol"] == "time-inputs-1" and set(data["studies"]) == {NAME}
          and data["ranking"] == hash_value(ranking), "Wrong context study")
    sample = data["studies"][NAME]
    records = sample["records"]
    members = first["link"][NAME] + second["studies"][NAME]["links"]
    links = choose(records, members)
    check(links == sample["links"] and all(re.fullmatch("[a-f0-9]{64}", sample[k])
                                          for k in ("inputs", "references")), "Sample changed")
    groups = {}
    for item, raw in zip(records, ranking["studies"][NAME]["rows"], strict=True):
        check(groups.setdefault(item["group"], raw["fold"]) == raw["fold"], "Dialogue split")
    check(len(groups) == 10 and len({v["group"] for v in links}) == 8, "Missing conversation")
    return {"count": len(links), "when": sum(v["when"] for v in links),
            "reserved": sorted(RESERVED), "calls": len(links) * len(ARMS)}


def sources() -> tuple[Row, Row, Row]:
    return (baseline(), json.loads((RESULTS / "budgets.json").read_bytes()),
            json.loads((RESULTS / "adaptive.json").read_bytes()))


def prepare(root: Path, folder: Path, ranking: Row, first: Row, second: Row) -> Row:
    entries = load_inputs(root, NAME, json.loads(BASELINE.read_bytes())["datasets"][NAME])
    ranks = reproduce(entries, ranking["studies"][NAME])
    plans = ranking["summary"][NAME]["selection"]
    raw = json.loads((root / FILES[NAME][0]).read_bytes())
    records, contexts = [], []
    for n, (source, (docs, cases)) in enumerate(zip(raw, batches(root, NAME), strict=True)):
        stamps = bind(source["conversation"], docs)
        for case in cases:
            if case.skip:
                continue
            records.append({
                "id": identity(NAME, case.id), "group": n,
                "question": hash_value(re.findall(r"[^\W_]+", case.question.lower())),
                "when": bool(re.match(r"^when\b", case.question, re.I)),
            })
            contexts.append((case, docs, stamps))
    links = choose(records, first["link"][NAME] + second["studies"][NAME]["links"])
    items = []
    for link in links:
        i = link["index"]
        case, docs, stamps = contexts[i]
        fixed = entries[i].pool.order[plans[entries[i].fold]["fixed"]]
        passages, clips = {}, {}
        for arm in ARMS:
            ids = fixed if arm == "S" else ranks[i]["P" if arm == "P" else "T"]
            chunks = [(k, excerpt(case.question, docs[k], article=False)) for k in ids[:5]]
            passages[arm] = [decorate(stamps[k], text, arm) for k, (text, _) in chunks]
            clips[arm] = sum(clipped for _, (_, clipped) in chunks)
        items.append({"id": link["id"], "question": case.question,
                      "passages": passages, "clipped": clips})
    gold = _answers(NAME, root)
    refs = {item["id"]: gold[contexts[item["index"]][0].id] for item in links}
    save(folder / f"{NAME}-inputs.json", items)
    save(folder / f"{NAME}-references.json", refs)
    return {"records": records, "links": links, "inputs": hash_value(items),
            "references": hash_value(refs)}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Capture", folder.name, flush=True)
    inputs = sources()
    result = prepare(args.root, folder, *inputs)
    data = {"protocol": "time-inputs-1", "ranking": hash_value(inputs[0]),
            "studies": {NAME: result}}
    data["summary"] = replay(data, *inputs)
    save(folder / "time.json", data)
    print(data["summary"])


if __name__ == "__main__":
    main()
