"""GitHub.com, GET only. Never follow a URL supplied by a pull request or API payload."""

import base64
import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any

import httpx
import yaml
from pydantic import AwareDatetime, TypeAdapter, ValidationError

from server.core.errors import ConflictError, NotFoundError
from server.models.standard import Record

from .policy import (
    ID,
    Check,
    Document,
    Guide,
    Number,
    Proposal,
    Repo,
    Sha,
    Workflow,
    inspect_workflow,
)

Row = dict[str, Any]
MAX_BYTES = 4 * 1024 * 1024


@cache
def adapter(schema: Any) -> TypeAdapter[Any]:
    return TypeAdapter(schema)


class Pull(Record):
    number: ID
    repo: ID
    source: ID | None
    branch: str
    head: Sha
    base: Sha | None
    merge: Sha | None
    created: AwareDatetime
    closed: AwareDatetime | None
    state: str

    @classmethod
    def parse(cls, row: Row) -> "Pull":
        head, base = row["head"], row["base"]
        if row["state"] not in ("open", "closed") or type(row["draft"]) is not bool:
            raise ValueError("Unknown PR state.")
        state = row["state"]
        if row.get("merged") is True or row.get("merged_at"):
            state = "merged"
        elif state == "open" and row["draft"]:
            state = "draft"
        return cls(
            number=row["number"], repo=base["repo"]["id"], source=(head["repo"] or {}).get("id"),
            head=head["sha"], branch=head["ref"], base=base["sha"], merge=row["merge_commit_sha"],
            state=state, created=row["created_at"], closed=row["closed_at"],
        )


class GitHub:
    def __init__(self, client: httpx.Client, repository: str, user: int | None):
        self.client = client
        self.repository = repository
        self.user = user
        self.deadline = time.monotonic() + 60
        self.blobs: dict[tuple[str, str], Row] = {}
        self.validators: dict[str, tuple[str, Any]] = {}

    def get(self, route: str, **params: str | int) -> Any:
        if time.monotonic() > self.deadline:
            raise ValueError("Read deadline exceeded.")
        path = "/user" if route == "/user" else f"/repos/{self.repository}/{route}"
        # One client, one credential and one read. Never serve a local answer on an error.
        key = path + "?" + str(httpx.QueryParams(params))
        prior = self.validators.get(key)
        headers = {"If-None-Match": prior[0]} if prior else {}
        with self.client.stream("GET", path, params=params, headers=headers) as response:
            if response.status_code == 304 and prior is not None:
                return prior[1]
            if response.status_code in (401, 403, 404) and not (
                response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"
            ):
                raise NotFoundError("Work unavailable.")
            if response.status_code != 200 or 'rel="next"' in response.headers.get("link", ""):
                raise ValueError("Incomplete response.")
            data = bytearray()
            for chunk in response.iter_bytes(65536):
                if len(data) + len(chunk) > MAX_BYTES or time.monotonic() > self.deadline:
                    raise ValueError("Response limit.")
                data.extend(chunk)
            value = json.loads(data.decode("utf-8"))
            tag = response.headers.get("etag", "")
            if tag and tag.isascii() and tag.isprintable() and len(tag) <= 256:
                self.validators[key] = tag, value
            else:
                self.validators.pop(key, None)
            return value

    def page(self, route: str, key: str, **params: str) -> list[Row]:
        data = self.get(route, per_page=100, **params)
        items = data[key]
        if (not isinstance(items, list) or len(items) != data["total_count"]
                or len({item["id"] for item in items}) != len(items)):
            raise ValueError("Incomplete page.")
        return items

    def pull(self, subject: str) -> Pull:
        number = adapter(Number).validate_python(subject)
        if self.user is not None and self.get("/user")["id"] != self.user:
            raise NotFoundError("Work unavailable.")
        raw = self.get(f"pulls/{number}")
        repo = raw["base"]["repo"]
        if (str(raw["number"]) != number or repo["full_name"].lower() != self.repository.lower()
                or (self.user is None and repo["private"] is not False)):
            raise NotFoundError("Work unavailable.")
        return Pull.parse(raw)

    def file(self, path: str, commit: str) -> Row:
        key = path, commit
        if key not in self.blobs:
            row = self.get(f"contents/{path}", ref=commit)
            if row["type"] != "file" or row["path"] != path:
                raise ValueError("Unavailable file.")
            self.blobs[key] = row
        return self.blobs[key]

    def runs(self, pr: Pull) -> list[Row]:
        rows = self.page("actions/runs", "workflow_runs", head_sha=pr.head, event="pull_request")
        for row in rows:
            if (row["event"] != "pull_request" or row["head_sha"] != pr.head
                    or row["repository"]["id"] != pr.repo):
                raise ValueError("Inconsistent runs.")
        return [r for r in rows if not r["pull_requests"]
                or any(p["number"] == pr.number for p in r["pull_requests"])]

    def jobs(self, run: Row) -> list[Row]:
        rid, attempt = (adapter(ID).validate_python(run[k]) for k in ("id", "run_attempt"))
        rows = self.page(f"actions/runs/{rid}/attempts/{attempt}/jobs", "jobs")
        for row in rows:
            if (row["run_id"], row["run_attempt"], row["head_sha"]) != (
                rid, attempt, run["head_sha"],
            ):
                raise ValueError("Inconsistent receipt.")
        return rows


@contextmanager
def connection(
    repository: str, user: int | None, transport: httpx.BaseTransport | None,
) -> Iterator[GitHub]:
    repo = adapter(Repo).validate_python(repository)
    if repo.split("/")[1] in (".", ".."):
        raise ValueError("Invalid repository.")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if user is not None:
        token = os.environ.get("AGL_GITHUB_TOKEN", "")
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise NotFoundError("Missing authorization.")
        headers["Authorization"] = "Bearer " + token
    try:
        with httpx.Client(base_url="https://api.github.com", headers=headers, timeout=12,
                          transport=transport, trust_env=False, follow_redirects=False) as client:
            yield GitHub(client, repo, user)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError, AttributeError,
            OverflowError, yaml.YAMLError):
        raise ConflictError("GitHub evidence incomplete. Check the source and retry.") from None


def decode(blob: Row) -> str:
    if blob["encoding"] != "base64":
        raise ValueError("Unsupported source.")
    return base64.b64decode("".join(blob["content"].split()), validate=True).decode("utf-8")


def latest(rows: list[Row], workflow: int) -> Row | None:
    applicable = [r for r in rows if r["workflow_id"] == workflow]
    if not applicable:
        return None
    numbers = {adapter(ID).validate_python(r["run_number"]) for r in applicable}
    if len(numbers) != len(applicable):
        raise ValueError("Run order unclear.")
    return max(applicable, key=lambda r: r["run_number"])


def discover(
    repository: str, subject: str, *, user: int | None = None, guide: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Proposal:
    with connection(repository, user, transport) as gh:
        pr = gh.pull(subject)
        if pr.base is None:
            raise ValueError("No base.")
        workflows = gh.page("actions/workflows", "workflows")
        runs = gh.runs(pr)
        files, checks = [], []
        for flow in workflows:
            if flow["state"] != "active":
                continue
            try:
                path = adapter(Workflow).validate_python(flow["path"])
            except ValidationError:
                continue  # e.g. GitHub-generated Pages workflows without repository YAML.
            files.append(path)
            run = latest(runs, flow["id"])
            if not run or run["path"] != path:
                continue
            blob = gh.file(path, pr.base)
            targets = inspect_workflow(decode(blob))
            names = [j["name"] for j in gh.jobs(run)]
            for name, target in targets.items():
                if names.count(name) == 1:
                    checks.append(Check(
                        workflow=flow["id"], path=path, blob=blob["sha"], job=name,
                        target="head" if target == "head" else "merge",
                        merge_name=target == "merge_name",
                    ))
        doc = None
        if guide is not None:
            path = adapter(Document).validate_python(guide)
            doc = Guide(path=path, commit=pr.base, blob=gh.file(path, pr.base)["sha"])
        if gh.pull(subject) != pr:
            raise ValueError("Pull request changed.")
        return Proposal(repository=repository, repository_id=pr.repo, user=user,
                        reference=pr.base, workflows=tuple(files), guide=doc, checks=tuple(checks),
                        unavailable=len(workflows) - len(files))
