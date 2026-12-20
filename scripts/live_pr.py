"""Optional current-state check, separate from historical scoring. Requires GitHub CLI."""

import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
from agent_growth.pr.cli import command
from agent_growth.pr.github import connection, latest
from agent_growth.pr.review import compact

from scripts.capture_pr import NUMBERS, REPO
from scripts.pr_evidence import FLOW, simple
from scripts.verify_pr import prepare, states


class PublicAPI(httpx.BaseTransport):
    """Measurement only. Delegate a fixed set of public GETs to gh without exporting its token."""

    def __init__(self):
        self.reads = 0
        self.received = 0

    def handle_request(self, request):
        url = request.url
        allowed = re.fullmatch(
            rf"/repos/{re.escape(REPO)}/(?:pulls(?:/[0-9]+)?|actions/runs|"
            r"actions/runs/[0-9]+/attempts/[0-9]+/jobs|contents/\.github/workflows/ci\.yml)",
            url.path,
        )
        if request.method != "GET" or url.host != "api.github.com" or not allowed:
            raise ValueError("Outside fixed public check.")
        for retry in range(2):
            self.reads += 1
            result = subprocess.run(
                ["gh", "api", "--hostname", "github.com", "--method", "GET", "--include",
                 url.raw_path.decode("ascii").lstrip("/")],
                capture_output=True, timeout=25,
            )
            header, _, body = result.stdout.replace(b"\r\n", b"\n").partition(b"\n\n")
            if header.startswith(b"HTTP/"):
                status = int(header.split()[1])
                self.received += len(body)
                lines = [v for v in header.splitlines() if v.lower().startswith(b"link:")]
                return httpx.Response(status, content=body, headers={
                    b"Link": b",".join(v.partition(b":")[2].strip() for v in lines),
                })
            if not retry:
                time.sleep(1)
        raise httpx.ReadError("Public metadata unavailable.")


def current(subject, role, root):
    if int(subject) not in NUMBERS:
        raise ValueError("Outside frozen sample.")
    bridge = PublicAPI()
    start = time.perf_counter()
    if role == "script":
        with connection(REPO, None, bridge) as source:
            pr = source.pull(subject)
            run = latest(source.runs(pr), FLOW)
            rows = simple(dict(head=pr.head, runs=[run] if run else [],
                               jobs={str(run["id"]): source.jobs(run)} if run else {}))
            result = dict(at=datetime.now(UTC).isoformat(), head=pr.head, state=pr.state,
                          states=[r["result"] for r in rows], bytes=len(compact(rows).encode()))
    else:
        prepare(root, role, subject)
        packet = command(["--home", str(root), "get", subject], transport=bridge)
        data = packet["context"]
        result = dict(at=data["observed_at"], head=data["head"], state=data["state"],
                      states=states(packet), bytes=packet["bytes"], complete=data["complete"],
                      bindings=[i.get("binding") for i in data["checks"]])
    return dict(**result, requests=bridge.reads, received=bridge.received,
                ms=round(1000 * (time.perf_counter() - start), 2))


def run(out):
    out.mkdir(parents=True)
    with (out / "live.jsonl").open("x", encoding="utf8", newline="\n") as stream:
        for number in NUMBERS:
            line = {"pr": number}
            for role in ("developer", "script", "reviewer"):
                root = out / str(number) / role
                worker = subprocess.run(
                    [sys.executable, "-B", "-m", "scripts.live_pr", "--worker",
                     str(number), role, str(root)], timeout=120, capture_output=True,
                )
                if worker.returncode:
                    raise RuntimeError(f"Could not verify public PR {number}, role {role}.")
                line[role] = json.loads(worker.stdout)
            stream.write(compact(line) + "\n")
            stream.flush()
            print(number, "checked", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        print(compact(current(sys.argv[2], sys.argv[3], Path(sys.argv[4]))))
    else:
        run(Path(sys.argv[1]).absolute())
