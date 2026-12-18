"""Offline recount of per-document review yield and unseen-task retrieval changes."""

import math
import re

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.review_queue import LIMIT, METHODS, primary


def validate(arm: str, rows: list[Row], field: str, log: list[Row]) -> int:
    indices = [item["i"] for item in log]
    check(len(set(indices)) == len(indices) <= LIMIT and arm in METHODS, "Bad review sample")
    check(all(type(i) is int and 0 <= i < len(rows) for i in indices), "Wrong worker")
    check(all(type(d["priority"]) in (int, float) and math.isfinite(d["priority"]) for d in log)
          and log == sorted(log, key=lambda d: (-d["priority"], hash_value(["check", d["i"]]))),
          "Different queue order")
    for item in log:
        row = rows[item["i"]]
        hits = row["positions"][field]
        rank = item["rank"]
        check(any(p <= 5 for p in hits) and type(item["accepted"]) is bool
              and bool(re.fullmatch("[a-f0-9]{64}", item["choice"])),
              "Invalid or unconfirmed task")
        if arm == "sixth":
            check(rank == 6 and item["priority"] == 0, "Not the sixth source")
        if rank is None:
            # The original public position trace cuts off at ten. An accepted document
            # outside it requires at least one remaining eligible reference.
            check(not item["accepted"] or row["available"] > len(hits), "No unseen reference")
        else:
            check(type(rank) is int and 6 <= rank <= 10
                  and item["accepted"] is (rank in hits), "Different public evidence")
    return sum(d["accepted"] for d in log)


def _proofs(audit: Row, total: int, events: set[str]) -> None:
    check(audit["retired"] == len(audit["proofs"]) == total, "Missing reviewed replacement")
    for proof in audit["proofs"]:
        check(proof["blocked"] is True and proof["missed"] is True and proof["review"]
              and proof["event"] not in events and len(proof["fingerprint"]) == 64,
              "Missing or repeated approval")
        events.add(proof["event"])


def _changes(rows: list[Row], arm: str) -> Row:
    gained = lost = 0
    for row in rows:
        expected = row["needed"]
        first, next_ = (sum(p <= 5 for p in row["positions"][key]) == expected
                        for key in ("visible", arm))
        gained += next_ and not first
        lost += first and not next_
    return {"gained": gained, "lost": lost}


def exposure(rows: list[Row], trial: Row, arm: str) -> Row:
    """Reconstruct global task indices from overlapping historical selections."""
    seen, useful = set(), set()
    outside = 0
    net = []
    for held, audit in enumerate(trial["log"]):
        _, workers, _, _ = crossfit(held)
        original = [i for i, r in enumerate(rows) if r["fold"] in workers]
        for item in audit["groups"][arm]:
            index = original[item["i"]]
            seen.add(index)
            if item["accepted"]:
                useful.add(index)
                outside += item["rank"] is None
        cohort = [{**r, "positions": p} for r, p in zip(rows, trial["positions"], strict=True)
                  if r["fold"] == held]
        changes = _changes(cohort, arm)
        net.append(changes["gained"] - changes["lost"])
    return {"distinct": len(seen), "useful": len(useful), "net": net, "outside_trace": outside}


def measure(rows: list[Row], plans: list[Row], prior: Row, trial: Row) -> Row:
    check(len(trial["log"]) == FOLDS, "Missing review round")
    paired = []
    for before, altered, old in zip(rows, trial["positions"], prior["positions"], strict=True):
        check(set(altered) == {"visible", *METHODS} and altered["visible"] == old["visible"],
              "Different display baseline")
        paired.append({**before, "positions": altered})
    events: set[str] = set()
    reviews = dict.fromkeys(METHODS, 0)
    used = dict.fromkeys(METHODS, 0)
    for held, audit in enumerate(trial["log"]):
        _, workers, _, _ = crossfit(held)
        history = [r for r in rows if r["fold"] in workers]
        field = plans[held]["fixed"]
        check(set(audit["groups"]) == set(METHODS)
              and audit["count"] == prior["log"][held]["count"],
              "Wrong comparison or feedback count")
        shared: dict[tuple[int, str], tuple[bool, int | None]] = {}
        for arm, log in audit["groups"].items():
            n = validate(arm, history, field, log)
            possible = audit["possible"]["sixth" if arm == "sixth" else "extra"]
            check(type(possible) is int and 0 < possible <= audit["count"]
                  and len(log) == min(LIMIT, possible), "Incomplete review queue")
            for item in log:
                pair = (item["i"], item["choice"])
                value = (item["accepted"], item["rank"])
                check(shared.setdefault(pair, value) == value, "Inconsistent judgments")
            if arm == "shown":
                _proofs(audit, n, events)
            if n == 0:
                check(all(r["positions"][arm] == r["positions"]["visible"]
                          for r in paired if r["fold"] == held),
                      "Ranking changed without any new feedback")
            reviews[arm] += len(log)
            used[arm] += n
    arms = {}
    for arm in METHODS:
        arms[arm] = {
            **score_rows(paired, arm), **_changes(paired, arm),
            "reviewed": reviews[arm], "accepted": used[arm], "misses": reviews[arm] - used[arm],
            "accept_rate": used[arm] / reviews[arm],
            "per_hit": reviews[arm] / used[arm] if used[arm] else None,
        }
    reference = score_rows(paired, "visible")
    return {"arms": arms, "visible": reference, "verified": len(events),
            "signal": primary(arms, reference)}
