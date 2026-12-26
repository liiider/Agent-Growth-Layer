"""Authenticate a personal key before any context request."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version

import httpx
from openviking_sdk import OpenVikingError, SyncHTTPClient

from .config import SHARED, Member, Problem, Workspace


def check_status(response: httpx.Response) -> None:
    if response.status_code in (401, 403, 409):
        raise Problem({401: "credentials", 403: "forbidden", 409: "conflict"}[response.status_code])
    if response.is_server_error or response.is_redirect:
        raise Problem("unavailable")


async def check_response(response: httpx.Response) -> None:
    check_status(response)
    # The SDK treats an unreadable JSON page as an empty listing.
    if response.is_success:
        await response.aread()
        obj = response.json()
        if not isinstance(obj, dict) or obj.get("status") != "ok" or obj.get("result") is None:
            raise Problem("unavailable")


@dataclass(frozen=True)
class Connection:
    config: Workspace
    name: str
    member: Member
    server: str
    sdk: SyncHTTPClient

    def identity(self) -> dict[str, str]:
        return {
            "workspace": self.config.workspace,
            "member": self.name,
            "server": self.server,
            "sdk": version("openviking-sdk"),
        }

    def shared(self, *, writing: bool = False) -> str:
        folder = self.config.directory
        if writing:
            if not self.member.write:
                raise Problem("forbidden")
            self.check_audience(folder)
        else:
            # The account root always grants manage while ACLs are enabled.
            # Reading its ACL fails when the server has switched enforcement off.
            if self.sdk.acl_get(SHARED).get("uri") != SHARED:
                raise Problem("forbidden")
            stat = self.sdk.stat(folder)
            if stat.get("access") not in ("read", "write", "manage") or not stat.get("isDir"):
                raise Problem("forbidden")
        return folder

    def check_audience(self, uri: str) -> None:
        report = self.sdk.acl_get(uri)
        allowed = {
            "user:" + m.user: {"read", "write", "manage"} if m.write else {"read"}
            for m in self.config.members.values()
        }
        entries = report.get("effective_entries")
        if report.get("uri") != uri or not isinstance(entries, list) or not entries:
            raise Problem("forbidden")
        for grant in entries:
            if grant.get("level") not in allowed.get(grant.get("principal"), set()):
                raise Problem("forbidden")
        if {"principal": "user:" + self.member.user, "level": "manage"} not in entries:
            raise Problem("forbidden")


def sdk_problem(exc: OpenVikingError) -> Problem:
    return Problem(
        {
            "UNAUTHENTICATED": "credentials",
            "PERMISSION_DENIED": "forbidden",
            "NOT_FOUND": "not_visible",
            "CONFLICT": "conflict",
            "ALREADY_EXISTS": "conflict",
            "INVALID_ARGUMENT": "invalid",
        }.get(exc.code, "unavailable")
    )


def validate_key(key: str | None) -> str:
    """Reject missing credentials and characters that are invalid in HTTP headers."""
    if not key or not key.isascii() or any(ord(c) <= 32 for c in key):
        raise Problem("credentials")
    return key


def secret(name: str) -> str:
    return validate_key(os.environ.get(name))


@contextmanager
def connect(
    config: Workspace, *, collector: bool = False, member_key: str | None = None
) -> Iterator[Connection]:
    """Authenticate a request-local member or a host-managed CLI/collector credential."""
    if collector:
        if member_key is not None:
            raise Problem("invalid")
        key = secret(config.intake().credential_env)
    else:
        key = validate_key(member_key) if member_key is not None else secret(config.credential_env)
    # SDK health() returns a boolean, omitting the resolved account, user and role.
    response = httpx.get(
        config.url + "/health", headers={"X-API-Key": key}, timeout=10, trust_env=False
    )
    check_status(response)
    response.raise_for_status()
    identity = response.json()
    if identity.get("status") != "ok" or identity.get("healthy") is not True:
        raise Problem("unavailable")
    if (
        identity.get("auth_mode") != "api_key"
        or identity.get("account_id") != config.account
        or identity.get("role") != "user"
    ):
        raise Problem("forbidden")
    if collector:
        user = config.intake().collector
        members = {user: ("collector", Member(user=user, private=True))}
    else:
        members = {member.user: (name, member) for name, member in config.members.items()}
    if identity.get("user_id") not in members:
        raise Problem("forbidden")
    name, member = members[identity["user_id"]]
    sdk = SyncHTTPClient(
        url=config.url,
        api_key=key,
        account=config.account,
        user=member.user,
        auth_mode="api_key",
        extra_headers={},
        timeout=20,
        profile_enabled=False,
        event_hooks={"response": [check_response]},
    )
    sdk.initialize()
    try:
        yield Connection(config, name, member, identity["version"], sdk)
    finally:
        sdk.close()
