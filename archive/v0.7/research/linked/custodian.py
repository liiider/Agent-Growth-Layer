"""Isolation checks before the run; never print the sealed questions or hidden labels."""

import re
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations

from research.handoff import shop

from . import evidence as ev
from .study import AUTHOR, CAL, HISTORY, RUN, Row, read, require

REVIEW = RUN / "sealed/review"
GOLD = REVIEW / "final.json"
TRUTH = HISTORY / "reviewed.json"


def check_row(q: Row) -> None:
    require(set(q) == {"id", "role", "topic", "lines"}, "Unexpected visible attribute")
    require(re.fullmatch("[a-zA-Z0-9_-]{1,48}", q["id"]), "Unsafe ID")
    require(q["topic"] in shop.topics() and q["role"] in ev.ROLES and q["lines"],
            "Scope missing")
    for channel, text in q["lines"]:
        require(channel in ev.CHANNELS[q["role"]], "Unapproved document")
        require(isinstance(text, str) and text.strip() and "\n" not in text
                and not re.search(r"[A-E][1-5]@[12]", text), "Invalid source line")


def examine() -> dict[str, int]:
    terminal, gold = read(AUTHOR/"visible.json"), read(GOLD)
    calibration, verified = read(CAL/"visible.json"), read(CAL/"labels.json")
    require(len(terminal) == len(gold) == 25 and len(calibration) == len(verified) == 20,
            "Wrong bank size")
    require(Counter((q["topic"], q["role"]) for q in calibration)
            == {(t, r): 2 for t in shop.topics() for r in ev.ROLES}, "Calibration scope")
    types = set()
    shifts = set()
    ids: set[str] = set()
    texts = []
    holds = exceptions = checks = 0
    for i, q in enumerate(terminal + calibration):
        check_row(q)
        name, topic, role = q["id"], q["topic"], q["role"]
        require(name not in ids, "Duplicate ID")
        ids.add(name)
        texts.append("".join(re.sub(r"[\W\d]+", "", line) for _, line in q["lines"]))
        labels = gold[name]["labels"] if i < 25 else verified[name]
        require(ev.labels_ok(labels, len(ev.fields(topic)), len(q["lines"])), "Invalid evidence")
        if i >= 25:
            continue
        label = gold[name]
        kind = int(label["kind"])
        require(1 <= kind <= 5 and role == ev.ROLES[(ord(topic)-65 + kind-1) % 2],
                f"Wrong role rotation at ordinal {i}")
        types.add((topic, kind))
        decisions = [ev.next_step(topic, v, ev.bits(labels), role) for v in (1, 2)]
        require(decisions == label["decision"], f"Independent decision mismatch at ordinal {i}")
        require(len(label["exception"]) == 2 and all(type(x) is bool for x in label["exception"]),
                "Invalid exception tag")
        shifts.add((topic, decisions[0] != decisions[1]))
        holds += "C3@2" in decisions
        exceptions += sum(label["exception"])
        checks += any("-" in d for d in decisions)
    require(len(types) == 25 and len(shifts) == 10 and min(holds, exceptions, checks) > 0,
            "Terminal strata missing")
    for a, b in combinations(texts, 2):
        require(SequenceMatcher(None, a, b).ratio() < 0.9, "Near duplicate, needs review")
    return dict(terminal=25, calibration=20, versions=2)


def histories() -> dict[str, int]:
    logs, verified = read(HISTORY/"logs.json"), read(TRUTH)
    require(len(logs) == len({r["id"] for r in logs}) == 240 and len(verified) == 80,
            "Wrong discovery sizes")
    lookup = {r["id"]: r for r in logs}
    require(Counter(lookup.keys()) == Counter(i for t in verified for i in t["ids"]),
            "Missing provenance")
    require(Counter(t["kind"] for t in verified) == {
        "普通肯否": 10, "漏证": 10, "晚到": 5, "重试": 5, "多人错": 10, "偏好": 10,
        "纠正伴报错": 10, "缺时": 10, "限岗": 10}, "Scenario count")
    require(Counter((r["topic"], r["role"]) for r in logs)
            == {(t, r): 24 for t in shop.topics() for r in ev.ROLES}, "Wrong discovery scope")
    for row in logs:
        require(not {"eligible", "kind", "label", "gold"}.intersection(row), "Label exposed")
        require(row["channel"] in ev.CHANNELS[row["role"]]
                and row["field"] in ev.fields(row["topic"])
                and row["source"] in {r["source"] for r in shop.current(row["topic"], 1)},
                "Invalid origin")
    for t in verified:
        require(len(t["ids"]) == 3 and type(t["eligible"]) is bool, "Malformed reference")
        group = [lookup[i] for i in t["ids"]]
        require(len({r["agent"] for r in group}) >= 2, "Duplicate operators")
        require(len({ev.group(r) for r in group}) == 1, "Ambiguous claim")
    require(len({ev.group(r) for r in logs}) == 80, "Ambiguous keys")
    return dict(logs=240, claims=80)
