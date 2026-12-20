"""Evaluate every declared check against its own target and latest attempt."""

from datetime import UTC, datetime

import httpx
from pydantic import AwareDatetime

from server.core.errors import ConflictError, NotFoundError

from .github import GitHub, Pull, Row, adapter, connection, decode, latest
from .policy import ID, Check, Profile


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
                    jobs = gh.jobs(run)
            groups[check.workflow] = run, link, jobs, ok
        item = evaluate(check, pr, *groups[check.workflow], now, profile.repository)
        if pr.state in ("closed", "merged"):
            item["next"] = "history"
        result.append(item)
    return result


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
            after = observe(gh, profile, pr, datetime.now(UTC))
            if gh.pull(subject) == pr and before == after:
                return pr, after, guide, datetime.now(UTC)
    raise ConflictError("PR or evidence changed during the read. Retry.")
