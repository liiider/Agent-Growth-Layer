"""Frozen historical comparison. This module has no AGL or model imports."""

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from scripts.capture_pr import JOBS, NUMBERS, REPO, WORKFLOW

EVIDENCE = Path(__file__).resolve().parents[1] / "docs/testing/v0.7/evidence.jsonl"
SHA256 = "8799b15b386bad7336e0c7e9317d17cb060f7af82f5d86c093aff016eee730ab"
BLOB = "4eb4cbdcfcb4e505094fbd3f827f3d6b4e64f1b0"
FLOW = 373261


def cases():
    raw = EVIDENCE.read_bytes().replace(b"\r\n", b"\n")
    records = [json.loads(line) for line in raw.splitlines()]
    if hashlib.sha256(raw).hexdigest() != SHA256 or tuple(p["number"] for p in records) != NUMBERS:
        raise ValueError("Not the frozen cohort.")
    return records


def cutoff(case, seconds):
    start = min((r["created"] for r in case["runs"] if r["created"] >= case["created"]),
                default=case["created"])
    instant = datetime.fromisoformat(start) + timedelta(seconds=seconds)
    return instant.strftime("%Y-%m-%dT%H:%M:%SZ")


def frame(case, seconds):
    """Only fields visible by this cutoff can be serialized into a worker's input."""
    at = cutoff(case, seconds)

    def known(t):
        return t if t and t <= at else None

    header = {k: case[k] for k in ("number", "repo", "source", "branch", "head", "created")}
    peers = [
        dict(number=p["number"], created_at=p["created"], closed_at=known(p["closed"]),
             base=dict(repo=dict(id=p["repo"])),
             head=dict(ref=p["branch"], sha=p["head"], repo=dict(id=p["source"])))
        for p in case["peers"] if known(p["created"])
    ]
    runs, jobs = [], {}
    for run in case["runs"]:
        if not known(run["created"]):
            continue
        attempts = [a for a in run["attempts"] if known(a["started"])]
        if not attempts:
            continue
        attempt = max(attempts, key=lambda a: a["number"])
        refs = [dict(number=r["number"], head=dict(sha=r["head"])) for r in run["refs"]]
        runs.append(dict(
            id=run["id"], run_attempt=attempt["number"], run_number=run["sequence"],
            created_at=run["created"], event="pull_request", workflow_id=FLOW, path=WORKFLOW,
            head_sha=case["head"], repository=dict(id=case["repo"]), pull_requests=refs,
            head_branch=run["branch"], head_repository=dict(id=run["source"]),
        ))
        for visible in attempts:
            rows = []
            for j in visible["jobs"]:
                if not known(j["created_at"]):
                    continue
                started, ended = known(j["started_at"]), known(j["completed_at"])
                rows.append(dict(
                    id=j["id"], name=j["name"], run_id=run["id"], run_attempt=visible["number"],
                    head_sha=case["head"], created_at=j["created_at"], started_at=started,
                    completed_at=ended, conclusion=j["conclusion"] if ended else None,
                    status="completed" if ended else "in_progress" if started else "queued",
                ))
            jobs[f"{run['id']}/{visible['number']}"] = rows
        jobs[str(run["id"])] = jobs[f"{run['id']}/{attempt['number']}"]
    return dict(**header, at=at, closed=known(case["closed"]), definition=case["definition"],
                runs=runs, jobs=jobs, peers=peers)


def reference(case, seconds):
    """Recount directly from the public records, without frame() or any product code."""
    time = cutoff(case, seconds)
    results = ["unknown"] * len(JOBS)
    candidates = [r for r in case["runs"] if case["created"] <= r["created"] <= time]
    if not candidates or case["repo"] != 10031701 or case["definition"] != BLOB:
        return results
    active = max(candidates, key=lambda r: r["sequence"])
    if active["refs"]:
        links = [(p["number"], p["head"]) for p in active["refs"]]
        if links != [(case["number"], case["head"])]:
            return results
    else:
        possible = [p["number"] for p in case["peers"] if p["created"] <= active["created"]
                    and (not p["closed"] or p["closed"] >= active["created"])]
        if (possible != [case["number"]] or active["branch"] != case["branch"]
                or active["source"] != case["repo"] or case["source"] != case["repo"]):
            return results
    attempts = sorted((a["number"], a["jobs"]) for a in active["attempts"]
                      if a["started"] and a["started"] <= time)
    if not attempts:
        return results
    for i, name in enumerate(JOBS):
        jobs = [j for j in attempts[-1][1] if j["name"] == name and j["created_at"] <= time]
        if len(jobs) == 1:
            row = jobs[0]
            if row["completed_at"] and row["completed_at"] <= time:
                results[i] = row["conclusion"] or "unknown"
            elif row["completed_at"]:
                results[i] = "wait"
    return results


def simple(view):
    """Script baseline on the same PR scope, head, workflow, attempt and visible job rows."""
    runs = [r for r in view["runs"] if r["head_sha"] == view["head"]
            and r["workflow_id"] == FLOW and r["event"] == "pull_request"]
    run = max(runs, key=lambda r: r["run_number"], default=None)
    if not run:
        return [dict(job=j, result="unknown") for j in JOBS]
    rows = view["jobs"][str(run["id"])]
    results = []
    for name in JOBS:
        hits = [j for j in rows if j["name"] == name and j["head_sha"] == view["head"]
                and j["run_attempt"] == run["run_attempt"]]
        if len(hits) != 1:
            results.append(dict(job=name, result="unknown"))
            continue
        job = hits[0]
        results.append(dict(
            job=name, result=job["conclusion"] or "wait", attempt=job["run_attempt"],
            url=f"https://github.com/{REPO}/actions/runs/{job['run_id']}/job/{job['id']}",
        ))
    return results


def page_rows(view):
    """Visible Checks → Actions facts. No judgment about how a human would use them."""
    return [job for run in view["runs"] for job in view["jobs"][str(run["id"])]]
