"""Replay in fresh CLI and MCP processes. Only the controller opens the entire cohort."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx
from agent_growth.pr.cli import command
from agent_growth.pr.evidence import observe
from agent_growth.pr.github import Pull, Row, connection
from agent_growth.pr.policy import Check, Profile
from agent_growth.pr.review import Review, compact

from scripts.capture_pr import JOBS, REPO, WORKFLOW
from scripts.pr_evidence import BLOB, FLOW, cases, frame, page_rows, reference, simple

ROOT = Path(__file__).resolve().parents[1]
WORKER = [sys.executable, "-B", "-m", "scripts.verify_pr", "--worker"]


def write(path: Path, data):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(compact(data))


def read(path: Path):
    return json.loads(path.read_bytes())


def prepare(root: Path, role, subject):
    root.mkdir(parents=True)
    profile = Profile(
        repository=REPO, repository_id=10031701, actor=f"public-{role}", role=role,
        subjects=(subject,), checks=tuple(
            Check(workflow=FLOW, path=WORKFLOW, blob=BLOB, job=job, target="head") for job in JOBS
        ),
    )
    write(root / "pr.json", profile.model_dump())


def response(view, request):
    """Serve immutable, time-clipped job records. Never fabricate the historical base or merge."""
    path = request.url.path.removeprefix(f"/repos/{REPO}/")
    if path == "actions/runs" and request.url.params["head_sha"] == view["head"]:
        rows = view["runs"]
        value = dict(total_count=len(rows), workflow_runs=rows)
    elif path == "pulls":
        value = view["peers"]
    elif path == "contents/" + WORKFLOW and request.url.params["ref"] == view["head"]:
        value = dict(path=WORKFLOW, type="file", sha=view["definition"])
    else:
        (key,) = [k for k in view["jobs"] if "/" in k and path == (
            "actions/runs/" + k.replace("/", "/attempts/") + "/jobs"
        )]
        rows = view["jobs"][key]
        value = dict(total_count=len(rows), jobs=rows)
    return httpx.Response(200, json=value)


def worker(mode: str, location: str, subject: str, *run_ids: str):
    root = Path(location)
    view = read(root / ("first.json" if mode == "dev" else "second.json"))
    calls = 0

    def frozen(req):
        nonlocal calls
        calls += 1
        return response(view, req)

    class Replay(Review):
        def observe(self, profile, subject):
            at = datetime.fromisoformat(view["at"])
            pr = Pull.model_validate(dict(
                number=view["number"], repo=view["repo"], source=view["source"],
                branch=view["branch"], head=view["head"], base=None, merge=None,
                state="archived", created=view["created"], closed=view["closed"],
            ))
            with connection(REPO, None, httpx.MockTransport(frozen)) as source:
                return pr, observe(source, profile, pr, at), "", at

        def call(self, name, args):
            start = perf_counter()
            packet = super().call(name, args)
            if mode != "again":
                write(root / "cost.json", dict(
                    ms=round((perf_counter() - start) * 1000, 3), reads=calls,
                ))
            return packet

    if mode == "review":
        return command(["--home", location, "mcp"], reader=Replay)
    if mode == "dev":
        return command(["--home", location, "get", subject], reader=Replay)
    service = Replay(root)
    old = service.call("recheck_context", {"run_id": run_ids[0]})
    later = service.call("get_context", dict(subject=subject))
    duplicate = service.call("get_context", dict(subject=subject))
    if later["context"] != duplicate["context"]:
        raise AssertionError("Unstable observation.")
    with closing(sqlite3.connect(service.database)) as db:
        count = db.execute("SELECT count(*) FROM pr_receipts").fetchone()[0]
    return dict(recheck=old["status"], receipts=count, later=states(later))


def environment():
    return dict(PYTHONPATH=str(ROOT / "sdk/python"), PYTHONUTF8="1",
                PYTHONDONTWRITEBYTECODE="1", TEMP=os.getenv("TEMP", str(ROOT / "data")))


def shell(mode, home, subject, *extra):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "PATH", "TMP", "HOME", "USERPROFILE", "TMPDIR"}}
    out = subprocess.run([*WORKER, mode, str(home), subject, *extra], cwd=ROOT,
                         env={**env, **environment()}, capture_output=True, timeout=90)
    if out.returncode:
        raise RuntimeError(out.stderr.decode(errors="replace")[-1000:])
    return json.loads(out.stdout)


async def reviewer(home, subject):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = StdioServerParameters(command=WORKER[0], cwd=ROOT, env=environment(),
                                  args=[*WORKER[1:], "review", str(home), subject])
    async with asyncio.timeout(60):
        async with stdio_client(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            if names != {"get_context", "recheck_context"}:
                raise AssertionError("Unexpected tool surface.")
            reply = await session.call_tool("get_context", {"subject": subject})
            if reply.isError or not reply.structuredContent:
                raise RuntimeError("Reviewer did not receive a structured packet.")
            return reply.structuredContent


def states(packet):
    items = packet["context"]["checks"]
    if len(items) != len(JOBS) or {i["job"] for i in items} != set(JOBS):
        raise AssertionError("Incomplete checklist.")
    table = {i["job"]: "success" if i["status"] == "reusable"
             else "wait" if i["next"] == "wait"
             else i["reason"] if i.get("completed_at") else "unknown" for i in items}
    return [table[j] for j in JOBS]


def measure(case, view, packet, root, elapsed, seconds) -> Row:
    expected = reference(case, seconds)
    rows = page_rows(view)
    visible = {j["name"]: j["conclusion"] or "wait" for j in rows}
    native = [visible.get(j, "unknown") for j in JOBS]
    durations, control, size = [], [], 0
    for _ in range(101):
        start = perf_counter()
        control = simple(view)
        size = len(compact(control).encode())
        durations.append((perf_counter() - start) * 1000)
    actual = states(packet)
    for item in packet["context"]["checks"]:
        source = view["jobs"].get(f"{item.get('run')}/{item.get('attempt')}", [])
        matches = [j for j in source if j["name"] == item["job"]]
        if item.get("job_id") and not any(
            j["id"] == item["job_id"] and j["run_attempt"] == item["attempt"] for j in matches
        ):
            raise AssertionError("Wrong job reference.")
    if packet["context"]["complete"] != all(r == "success" for r in actual):
        raise AssertionError("False claim of completeness.")
    return dict(
        at=view["at"], states=actual, truth=expected, checks=native,
        script=[a["result"] for a in control], complete=packet["context"]["complete"],
        attempt=view["runs"][0]["run_attempt"] if view["runs"] else None,
        execution={i["job"]: i.get("attempt") for i in packet["context"]["checks"]},
        binding=packet["context"]["checks"][0].get("binding"),
        bytes=packet["bytes"], script_bytes=size, rows_bytes=len(compact(rows).encode()),
        script_ms=round(median(durations), 5), process_ms=round(elapsed * 1000, 2),
        **read(root / "cost.json"),
    )


async def pair(case, out, seconds=90) -> Row:
    n = str(case["number"])
    dev, review = out / n / "dev", out / n / "review"
    prepare(dev, "developer", n)
    first = frame(case, seconds)
    write(dev / "first.json", first)
    start = perf_counter()
    earlier = shell("dev", dev, n)
    a = measure(case, first, earlier, dev, perf_counter() - start, seconds)
    prepare(review, "reviewer", n)
    second = frame(case, 900)
    write(review / "second.json", second)
    start = perf_counter()
    later = await reviewer(review, n)
    b = measure(case, second, later, review, perf_counter() - start, 900)
    if (earlier["run_id"] == later["run_id"] or earlier["context"]["role"] != "developer"
            or later["context"]["role"] != "reviewer"):
        raise AssertionError("Sessions not independent.")
    write(dev / "second.json", second)
    back = shell("again", dev, n, earlier["run_id"])
    if back.pop("later") != b["states"]:
        raise AssertionError("Cross-role divergence.")
    changed = sum(x != y for x, y in zip(a["truth"], b["truth"], strict=True))
    if changed and back["recheck"] != "blocked":
        raise AssertionError("Old decision was not invalidated.")
    return dict(pr=int(n), developer=a, reviewer=b, changed=changed, **back)


async def run(out, seconds=90):
    out.mkdir(parents=True)
    mismatches = 0
    with (out / "results.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for case in cases():
            row = await pair(case, out, seconds)
            for role in ("developer", "reviewer"):
                group = row[role]
                mismatches += sum(x != y for x, y in zip(group["states"], group["truth"],
                                                         strict=True))
            stream.write(compact(row) + "\n")
            stream.flush()
            print(row["pr"], row["changed"], row["recheck"], flush=True)
    if mismatches:
        raise SystemExit(f"{mismatches} mismatched checks.")


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        data = worker(*sys.argv[2:])
        if data:
            print(compact(data))
    else:
        if sys.argv[2:] not in ([], ["--six-minute"]):
            raise SystemExit("Usage: python -m scripts.verify_pr FRESH_PATH [--six-minute]")
        asyncio.run(run(Path(sys.argv[1]).absolute(), 360 if sys.argv[2:] else 90))
