"""Only these inputs are available for selection: visible history and calibration."""

import time
from collections import Counter
from itertools import product
from pathlib import Path

from research.handoff import packets, shop

from . import evidence as ev
from .study import CAL, CALLS, HISTORY, RUN, Row, compact, digest, hashes, key, read, require, write

CARDS = RUN / "examples.json"
SCHEDULE = RUN / "terminal.json"
SEALED = RUN / "frozen.json"
LEARNED = RUN / "learned.json"
READY = RUN / "ready.json"
ARMS = "EABGCD"


def profile(rows: list[Row], verified: Row, predictions: dict[str, str]) -> Row:
    gaps: dict[str, Counter[str]] = {t: Counter() for t in shop.topics()}
    for q in rows:
        name, topic = q["id"], q["topic"]
        pred = ev.unpack(predictions[name], topic, len(q["lines"]))
        for i, field in enumerate(ev.fields(topic)):
            gaps[topic][field] += pred is None or pred[i][0] != verified[name][i][0]
    return gaps


def select(pool: list[Row], gaps: Row) -> Row:
    cards = {}
    for topic, role, version in product(shop.topics(), ev.ROLES, (1, 2)):
        for arm in "GC":
            item = ev.choose(pool, topic, role, version, {} if arm == "G" else gaps[topic])
            cards[f"{topic}-{role}-{version}-{arm}"] = {
                "example": ev.lesson(item) if item else "",
                "sources": item["supports"] if item else [],
                "field": item["field"] if item else None,
            }
    return cards


def task(name: str, body: str, limit: int, **details) -> Row:
    return dict(key=name, body=body, limit=limit, prompt=key(body), **details)


def initial() -> list[Row]:
    writers = [task(f"write-{i}", packets.writer(i), 4096) for i in (1, 2)]
    readers = [task("cal-"+r["id"], ev.prompt(r, "B", 1, ""), 512, id=r["id"])
               for r in read(CAL/"visible.json")]
    return writers + sorted(readers, key=lambda r: key(r["key"]))


def schedule(rows: list[Row], cards: Row) -> list[Row]:
    batch = []
    for row, version, arm in product(rows, (1, 2), ARMS):
        name = f"{arm}-{version}-{row['id']}"
        pick = "G" if arm == "D" else arm
        idx = f"{row['topic']}-{row['role']}-{version}-{pick}"
        example = cards.get(idx, {}).get("example", "")
        body = ev.prompt(row, arm, version, example)
        batch.append(task(name, body, 512, arm=arm, version=version, id=row["id"],
                          example=key(example) if example else None))
    return sorted(batch, key=lambda r: key(r["key"]))


def matches(job: Row, output: Row) -> bool:
    return all(job[f] == output.get(f) for f in ("key", "prompt", "limit"))


def gate(path: Path, expected: str) -> None:
    require(digest(path) == expected, "Input changed since seal")


def learn() -> None:
    start = time.perf_counter_ns()
    jobs = initial()
    labels = read(CAL/"labels.json")
    answers = {}
    paths = []
    for job in jobs:
        path = CALLS / (job["key"]+".json")
        require(path.is_file(), "Initial calls incomplete")
        paths.append(path)
        if "id" in job:
            record = read(path)
            require(matches(job, record), "Calibration mismatch")
            answers[job["id"]] = record["answer"]
    gaps = profile(read(CAL/"visible.json"), labels, answers)
    calibrated = time.perf_counter_ns()
    logs = read(HISTORY/"logs.json")
    candidates = ev.screen(logs)
    results = dict(gaps=gaps, accepted=candidates, votes=ev.screen(logs, votes=True),
                   cards=select(candidates, gaps))
    elapsed = time.perf_counter_ns() - calibrated
    if not CARDS.exists():
        write(CARDS, results)
    require(compact(read(CARDS)) == compact(results), "Inconsistent selection")
    write(LEARNED, {"initial": hashes(paths), "frozen": digest(SEALED), "cards": digest(CARDS),
                    "profile_ns": calibrated - start, "screen_and_select_ns": elapsed})


def prepare(rows: list[Row]) -> None:
    gate(CARDS, read(LEARNED)["cards"])
    batch = schedule(rows, read(CARDS)["cards"])
    require(len(batch) == len({job["key"] for job in batch}) == 300, "Wrong study size")
    if not SCHEDULE.exists():
        write(SCHEDULE, batch)
    require(batch == read(SCHEDULE), "Changed schedule")
    write(READY, {"learned": digest(LEARNED), "terminal": digest(SCHEDULE)})
