"""Learn how little to read from earlier outcomes. Never reuse old answers."""

import re
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value.answer_scoring import tokenize
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.team import elapsed

STUDY = "reading-bridge-1"
COST_ORDER = "FLPB"


def _title(text: str, title: str) -> re.Match[str] | None:
    if len(title) < 3:
        return None
    return re.search(r"(?<!\w)" + re.escape(title) + r"(?!\w)", text, re.I)


def _quote(text: str, match: re.Match[str]) -> str:
    before = list(re.finditer(r"\S+", text[:match.start()]))
    after = list(re.finditer(r"\S+", text[match.end():]))
    first = before[-14].start() if len(before) > 14 else 0
    last = match.end() + after[13].end() if len(after) > 14 else len(text)
    return ("… " if first else "") + text[first:last] + (" …" if last < len(text) else "")


def linked(question: str, docs: list[str]) -> tuple[list[str], list[int]]:
    check(len(docs) == 5 and all(d.partition("\n")[0].strip() for d in docs),
          "Expected five headed documents")
    headers = [d.partition("\n")[0] for d in docs]
    anchors = [i for i, h in enumerate(headers) if _title(question, h)]
    for j, name in enumerate(headers):
        if j not in anchors:
            for i in anchors:
                body = docs[i].partition("\n")[2]
                if found := _title(body, name):
                    return [headers[i] + "\n" + _quote(body, found), docs[j]], [i, j]
    return docs[:2], []


def terms(question: str, docs: list[str]) -> list[str]:
    names = {d.partition("\n")[0] for d in docs}
    for name in sorted(names, key=lambda v: (-len(v), v)):
        if len(name) >= 3:
            question = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", question, flags=re.I)
    return sorted({hash_value(t) for t in tokenize(question)})


def _contains(passage: str, candidates: list[tuple[str, ...]]) -> bool:
    for segment in passage.split("…"):
        words = tokenize(segment)
        for answer in candidates:
            if any(words[i:i + len(answer)] == answer for i in range(len(words))):
                return True
    return False


def boolean(aliases: list[str]) -> bool:
    return any(tokenize(x) in (("yes",), ("no",)) for x in aliases)


def hits(docs: dict[str, list[str]], aliases: list[str]) -> list[str]:
    if boolean(aliases):
        return []
    candidates = [t for v in aliases if (t := tokenize(v))]
    return [k for k in "BPFL" if any(_contains(d, candidates) for d in docs[k])]


def _position(record: Row) -> tuple[int, ...]:
    return tuple(min(n, 2) for n in record["link"])


def choose(task: Row, past: list[Row], mode: str) -> str:
    _, allowed, _, _ = crossfit(task["fold"])
    check(mode in "CK" and len(mode) == 1 and all(
        q["fold"] in allowed and q["id"] != task["id"] for q in past
    ), "Unknown mode or access outside training folds")
    terms_now = set(task["terms"])
    matches = []
    for case in past:
        old = set(case["terms"])
        if case["hits"] and (same := terms_now.intersection(old)):
            matches.append((len(same) / len(terms_now | old), case))
    if not matches:
        return "P"
    matches.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    if mode == "C":
        close = [q for _, q in matches if _position(q) == _position(task)]
        pool = close[:8] if len(close) >= 2 else [q for _, q in matches[:8]]
    else:
        pool = [q for strength, q in matches if strength == matches[0][0]]
    usable = []
    for k in COST_ORDER:
        count = sum(k in q["hits"] for q in pool)
        if mode == "K" and 2 * count > len(pool):
            usable.append(k)
        elif mode == "C" and count >= 2 and count > 4 * (len(pool) - count):
            usable.append(k)
    return min(usable, key=task["bytes"].__getitem__, default="P")


def decisions(rows: list[Row], saved: Row | None = None) -> Row:
    keys = {r["id"] for r in rows}
    check(len(keys) == len(rows) and (saved is None or saved.keys() == keys),
          "Repeated or missing decision")
    result = {}
    for task in rows:
        _, prior, _, _ = crossfit(task["fold"])
        history = [r for r in rows if r["fold"] in prior]
        target = {k: task[k] for k in ("id", "terms", "link", "fold", "bytes")}
        actions, costs = {}, {}
        for mode in "CK":
            start = perf_counter_ns()
            actions[mode] = choose(target, history, mode)
            costs[mode] = elapsed(start)
        key = task["id"]
        if saved is not None:
            old = saved[key]
            check(old["actions"] == actions and old["us"].keys() == costs.keys()
                  and all(type(v) is int and v > 0 for v in old["us"].values()),
                  "Selected context or duration changed")
            costs = old["us"]
        result[key] = {"actions": actions, "us": costs}
    return result
