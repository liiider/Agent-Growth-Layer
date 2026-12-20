"""Read the frozen public PR cohort via GitHub CLI. No repository checkout or job logs."""

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

REPO = "mainmatter/mainmatter.com"
REF = "c266ece42b11b1e97ebb5090c754a407f8f736ef"
WORKFLOW = ".github/workflows/ci.yml"
JOBS = ("Crawl Links", "Gravity", "Performance")
NUMBERS = (2921, 2922, 2923, 2924, 2925, 2926, 2927, 2928, 2929, 2930,
           2931, 2932, 2934, 2935, 2936, 2937, 2938, 2939, 2940, 2941)


def alias(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def pull(item):
    src = item["head"]
    return dict(number=item["number"], created=item["created_at"], closed=item["closed_at"],
                head=src["sha"], source=(src["repo"] or {}).get("id"), branch=alias(src["ref"]),
                base=item["base"]["sha"], repo=item["base"]["repo"]["id"])


def api(route, **params):
    target = route + ("?" + urlencode(params) if params else "")
    for delay in (0, 2, 6):
        time.sleep(delay)
        try:
            result = subprocess.run(
                ["gh", "api", "--hostname", "github.com", "--method", "GET", target],
                capture_output=True, timeout=35, check=False,
            )
            if not result.returncode:
                return json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError("Unable to verify public record. No substitute permitted.")


def checked(data, key):
    items = data[key]
    if len(items) != data["total_count"]:
        raise RuntimeError("Incomplete evidence page.")
    return items


def attempt(root, run, number):
    route = f"{root}/actions/runs/{int(run['id'])}/attempts/{number}"
    meta = api(route) if run["run_attempt"] > 1 else run
    jobs = checked(api(route + "/jobs", per_page=100), "jobs")
    fields = ("id", "name", "created_at", "started_at", "completed_at", "conclusion")
    selected = []
    for row in jobs:
        if (row["run_id"], row["run_attempt"], row["head_sha"]) != (
            run["id"], number, run["head_sha"],
        ):
            raise RuntimeError("Job association mismatch.")
        if row["name"] in JOBS:
            selected.append({k: row[k] for k in fields})
    return dict(number=number, started=meta["run_started_at"], jobs=selected,
                other_jobs=len(jobs) - len(selected))


def capture(number, blob, root):
    original = api(f"{root}/pulls/{number}")
    case = pull(original)
    if case["number"] != number or case["repo"] != 10031701:
        raise RuntimeError("Wrong PR.")
    response = api(f"{root}/actions/runs", event="pull_request", head_sha=case["head"],
                   per_page=100)
    runs = []
    for run in checked(response, "workflow_runs"):
        if run["workflow_id"] != 373261:
            continue
        if (run["event"], run["path"], run["head_sha"], run["repository"]["id"]) != (
            "pull_request", WORKFLOW, case["head"], case["repo"],
        ):
            raise RuntimeError("Wrong workflow run.")
        refs = [dict(number=p["number"], head=p["head"]["sha"], base=p["base"]["sha"])
                for p in run["pull_requests"]]
        runs.append(dict(
            id=run["id"], sequence=run["run_number"], created=run["created_at"],
            source=(run["head_repository"] or {}).get("id"), branch=alias(run["head_branch"]),
            refs=refs, attempts=[attempt(root, run, i) for i in range(1, run["run_attempt"] + 1)],
        ))
    peers = []
    if runs and case["source"] == case["repo"] and any(not r["refs"] for r in runs):
        group = api(root + "/pulls", state="all", per_page=100,
                    head="mainmatter:" + original["head"]["ref"])
        if len(group) >= 100:
            raise RuntimeError("Too many matching PRs.")
        peers = [pull(p) for p in group]
    if pull(api(f"{root}/pulls/{number}")) != case:
        raise RuntimeError("PR moved during capture.")
    return dict(**case, definition=blob(case["head"]), base_definition=blob(case["base"]),
                peers=peers, runs=runs)


def main(path):
    root = "repos/" + REPO
    search = api("search/issues", q=f"repo:{REPO} is:pr created:>=2026-10-20",
                 sort="created", order="asc", per_page=100)
    items = sorted((i["created_at"], i["number"]) for i in search["items"])
    if search["incomplete_results"] or tuple(n for _, n in items[:20]) != NUMBERS:
        raise RuntimeError("Sampling window has changed.")
    versions = {}

    def blob(sha):
        if not re.fullmatch("[0-9a-f]{40}", sha):
            raise ValueError("Invalid commit.")
        if sha not in versions:
            versions[sha] = api(f"{root}/contents/{WORKFLOW}", ref=sha)["sha"]
        return versions[sha]

    if blob(REF) != "4eb4cbdcfcb4e505094fbd3f827f3d6b4e64f1b0":
        raise RuntimeError("Pinned workflow mismatch.")
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for n in NUMBERS:
            case = capture(n, blob, root)
            case["collected"] = datetime.now(UTC).isoformat(timespec="seconds")
            stream.write(json.dumps(case, sort_keys=True, separators=(",", ":")) + "\n")
            stream.flush()
            print(n, "captured", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
