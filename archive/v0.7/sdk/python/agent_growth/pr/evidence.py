"""Evaluate every declared check against its own target and latest attempt."""

from datetime import UTC, datetime

import httpx
from pydantic import AwareDatetime

from server.core.errors import ConflictError, NotFoundError

from .github import GitHub, Pull, Row, adapter, connection, decode, latest
from .policy import ID, Check, Profile, Sha


def binding(pr: Pull, run: Row, peers: list[Row]) -> str:
    created = adapter(AwareDatetime).validate_python(run["created_at"])
    if created < pr.created or (pr.closed and created > pr.closed):
        return "unknown"
    refs = run["pull_requests"]
    if not isinstance(refs, list):
        raise ValueError("Invalid PR references.")
    if refs:
        if len(refs) == 1 and (refs[0]["number"], refs[0]["head"]["sha"]) == (pr.number, pr.head):
            return "direct"
        return "unknown"
    # Deleted branches often leave an empty pull_requests array. Never infer across forks.
    if (pr.source != pr.repo or (run["head_repository"] or {}).get("id") != pr.repo
            or run["head_branch"] != pr.branch):
        return "unknown"
    possible = []
    for item in peers:
        start = adapter(AwareDatetime).validate_python(item["created_at"])
        end = item["closed_at"]
        if start <= created and (not end or created <= adapter(AwareDatetime).validate_python(
            end
        )):
            possible.append(item)
    if len(possible) == 1:
        row = possible[0]
        if (row["number"] == pr.number and row["base"]["repo"]["id"] == pr.repo
                and row["head"]["repo"]["id"] == pr.repo and row["head"]["ref"] == pr.branch
                and row["head"]["sha"] == pr.head):
            return "unique_branch"
    return "unknown"


def original_jobs(gh: GitHub, run: Row, required: set[str]) -> list[Row]:
    """A partial rerun may copy a previous job under a new ID but keep its old timestamps."""
    attempts: dict[int, list[Row]] = {}
    resolved = []
    fields = ("name", "started_at", "completed_at", "status", "conclusion")
    for job in gh.jobs(run):
        if job["name"] not in required:
            continue
        while job["completed_at"] and (
            adapter(AwareDatetime).validate_python(job["completed_at"])
            < adapter(AwareDatetime).validate_python(job["created_at"])
        ):
            previous = job["run_attempt"] - 1
            if previous < 1 or run["run_attempt"] - previous > 5:
                raise ValueError("Cannot verify original execution.")
            if previous not in attempts:
                attempts[previous] = gh.jobs({**run, "run_attempt": previous})
            matches = [row for row in attempts[previous] if row["name"] == job["name"]]
            if len(matches) != 1 or any(matches[0][f] != job[f] for f in fields):
                raise ValueError("Inherited job does not match its source.")
            job = matches[0]
        resolved.append(job)
    return resolved


def evaluate(
    check: Check, pr: Pull, run: Row | None, link: str, jobs: list[Row],
    version_ok: bool, now: datetime, repo: str,
) -> Row:
    item: Row = dict(workflow=check.workflow, job=check.job, target=check.target,
                     status="needs_check", reason="no_run", next="verify")
    if not version_ok:
        return {**item, "reason": "definition_changed"}
    if not run:
        return item
    if link == "unknown" or run["path"] != check.path:
        return {**item, "reason": "unverified_run"}
    item.update(run=run["id"], attempt=run["run_attempt"], binding=link)
    if check.target == "merge":
        expected = f"AGL {pr.number} {pr.head} {pr.base} {pr.merge}"
        if (not check.merge_name or not pr.merge or not pr.base or pr.closed
                or run.get("display_title") != expected):
            return {**item, "reason": "unverified_merge"}
    matches = [j for j in jobs if j["name"] == check.job]
    if not matches:
        return {**item, "reason": "no_job"}
    if len(matches) != 1:
        raise ValueError("Conflicting job receipts.")
    job = matches[0]
    if job["run_attempt"] != run["run_attempt"]:
        item.update(workflow_attempt=run["run_attempt"], attempt=job["run_attempt"])
    jid = adapter(ID).validate_python(job["id"])
    started = adapter(AwareDatetime).validate_python(job["created_at"])
    if started > now:
        raise ValueError("Future job.")
    item.update(job_id=jid, url=f"https://github.com/{repo}/actions/runs/{run['id']}/job/{jid}")
    result = job["conclusion"]
    if job["status"] != "completed":
        if result or job["completed_at"] or job["status"] not in (
            "queued", "in_progress", "waiting", "pending", "requested",
        ):
            raise ValueError("Ambiguous job state.")
        return {**item, "reason": job["status"], "next": "wait"}
    end = adapter(AwareDatetime).validate_python(job["completed_at"])
    if not started <= end <= now:
        raise ValueError("Invalid job interval.")
    if result == "success" and not started <= adapter(AwareDatetime).validate_python(
        job["started_at"]
    ) <= end:
        raise ValueError("Invalid execution time.")
    item["completed_at"] = end.isoformat()
    if result == "success":
        return {**item, "reason": "success", "status": "reusable", "next": "review"}
    if result not in ("failure", "cancelled", "timed_out", "skipped", "neutral",
                      "action_required", "stale", "startup_failure"):
        raise ValueError("Unknown terminal result.")
    return {**item, "reason": result, "next": "fix" if result == "failure" else "verify"}


def observe(gh: GitHub, profile: Profile, pr: Pull, now: datetime) -> list[Row]:
    if pr.repo != profile.repository_id:
        raise NotFoundError("Work unavailable.")
    runs = gh.runs(pr)
    groups: dict[int, tuple[Row | None, str, list[Row], bool]] = {}
    peers = None
    result: list[Row] = []
    for check in profile.checks:
        if check.workflow not in groups:
            run = latest(runs, check.workflow)
            link, jobs = "unknown", []
            ok = all(gh.file(check.path, sha)["sha"] == check.blob
                     for sha in {pr.head, pr.base} if sha)
            if run:
                if adapter(AwareDatetime).validate_python(run["created_at"]) > now:
                    raise ValueError("Future run.")
                if not run["pull_requests"] and pr.source == pr.repo and peers is None:
                    owner = profile.repository.split("/")[0]
                    peers = gh.get("pulls", state="all", head=f"{owner}:{pr.branch}", per_page=100)
                    if not isinstance(peers, list) or len(peers) >= 100:
                        raise ValueError("Incomplete PR associations.")
                link = binding(pr, run, peers or [])
                if link != "unknown" and ok and run["path"] == check.path:
                    required = {c.job for c in profile.checks if c.workflow == check.workflow}
                    jobs = original_jobs(gh, run, required)
            groups[check.workflow] = run, link, jobs, ok
        item = evaluate(check, pr, *groups[check.workflow], now, profile.repository)
        if pr.state in ("closed", "merged"):
            item["next"] = "history"
        result.append(item)
    return result


def earlier_head(gh: GitHub, profile: Profile, pr: Pull, items: list[Row], now: datetime) -> None:
    """For a new operator with no local history, look back one directly linked PR revision."""
    missing = [
        (c, i) for c, i in zip(profile.checks, items, strict=True)
        if c.target == "head" and i["reason"] in ("no_run", "no_job", "queued", "in_progress")
    ]
    if not missing or pr.state not in ("open", "draft") or not pr.source:
        return
    past = gh.page("actions/runs", "workflow_runs", branch=pr.branch, event="pull_request")
    linked = []
    for run in past:
        refs = run["pull_requests"]
        if (run["event"] == "pull_request" and run["repository"]["id"] == pr.repo
                and run["head_branch"] == pr.branch and run["head_sha"] != pr.head
                and (run["head_repository"] or {}).get("id") == pr.source
                and len(refs) == 1 and refs[0]["number"] == pr.number
                and refs[0]["head"]["sha"] == run["head_sha"]
                and pr.created <= adapter(AwareDatetime).validate_python(run["created_at"]) <= now):
            linked.append(run)
    for workflow in {c.workflow for c, _ in missing}:
        run = latest(linked, workflow)
        if not run:
            continue
        sha = adapter(Sha).validate_python(run["head_sha"])
        affected = [(c, i) for c, i in missing if c.workflow == workflow]
        rule = affected[0][0]
        if run["path"] != rule.path or gh.file(rule.path, sha)["sha"] != rule.blob:
            continue
        jobs = original_jobs(gh, run, {c.job for c, _ in affected})
        for check, item in affected:
            proof = evaluate(check, pr, run, "direct", jobs, True, now, profile.repository)
            if proof["status"] == "reusable":
                item["previous"] = dict(head=sha, run=run["id"], attempt=proof["attempt"],
                                        job_id=proof["job_id"], reason="success")
                if item["reason"] in ("no_run", "no_job"):
                    item["status"] = "invalidated"


def guide_text(gh: GitHub, profile: Profile) -> str:
    guide = profile.guide
    if not guide:
        return ""
    source = gh.file(guide.path, guide.commit)
    if source["sha"] != guide.blob:
        raise ValueError("Guide changed.")
    text = decode(source).strip()
    if not text:
        raise ValueError("Missing guide.")
    return text


def read(
    profile: Profile, subject: str, transport: httpx.BaseTransport | None = None,
) -> tuple[Pull, list[Row], str, datetime]:
    with connection(profile.repository, profile.user, transport) as gh:
        for _ in range(2):
            pr = gh.pull(subject)
            before = observe(gh, profile, pr, datetime.now(UTC))
            guide = guide_text(gh, profile)
            earlier_head(gh, profile, pr, before, datetime.now(UTC))
            after = observe(gh, profile, pr, datetime.now(UTC))
            earlier_head(gh, profile, pr, after, datetime.now(UTC))
            if gh.pull(subject) == pr and before == after:
                return pr, after, guide, datetime.now(UTC)
    raise ConflictError("PR or evidence changed during the read. Retry.")
