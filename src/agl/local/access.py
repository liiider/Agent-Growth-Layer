"""One-use sign-in grants for the operator and invited readers."""

import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from openviking_sdk.errors import NotFoundError

from ..config import Member, Problem, Workspace
from ..records import digest
from ..server.auth import Sessions
from ..server.config import WorkspaceStore
from .bootstrap import COLLECTOR, FOLDER, MANAGER, SERVER, Account, client, store
from .devices import Devices, reader_origin

INVITATION_TTL = 15 * 60


class Launch:
    """A local Docker operator can start a single owner session without copying an API key."""

    def __init__(self, directory: Path):
        self.path = directory / "launch"

    def issue(self) -> str:
        token = secrets.token_urlsafe(32)
        store(self.path, digest(token))
        return token

    def consume(self, token: str) -> None:
        try:
            with self.path.open("r+", encoding="ascii") as stream:
                if time.time() - self.path.stat().st_mtime > 120 or not secrets.compare_digest(
                    stream.read(), digest(token)
                ):
                    raise Problem("credentials")
                stream.seek(0)
                stream.write("used")
                stream.truncate()
        except FileNotFoundError:
            raise Problem("credentials") from None


@dataclass(frozen=True)
class Invitation:
    fingerprint: str
    expires: float
    site: str


class Tickets:
    """Pending invitations hold no personal keys and grant no access until redeemed."""

    def __init__(self) -> None:
        self.pending: dict[str, Invitation] = {}

    def names(self) -> list[str]:
        now = time.monotonic()
        return [user for user, item in self.pending.items() if item.expires > now]

    def issue(self, user: str, site: str = "") -> str:
        self.pending = {name: self.pending[name] for name in self.names() if name != user}
        if len(self.pending) >= 64:
            raise Problem("rate_limited")
        token = secrets.token_urlsafe(32)
        self.pending[user] = Invitation(digest(token), time.monotonic() + INVITATION_TTL, site)
        return token

    def cancel(self, user: str) -> None:
        self.pending.pop(user, None)

    def revoke_site(self, site: str) -> None:
        self.pending = {user: item for user, item in self.pending.items() if item.site != site}

    def take(self, token: str, site: str = "") -> str:
        value = digest(token)
        for user, item in self.pending.items():
            if (
                secrets.compare_digest(value, item.fingerprint)
                and item.expires > time.monotonic()
                and item.site == site
            ):
                self.cancel(user)
                return user
        raise Problem("credentials")


class LocalAccess:
    def __init__(self, account: Account, directory: Path, *, state: Path | None = None):
        self.account = account
        self.launch = Launch(directory)
        self.tickets = Tickets()
        self.lock = threading.Lock()
        self.devices = Devices(state or directory, account.owner)
        self.site_file = (state or directory) / "reader-site"
        self.site = (
            reader_origin(self.site_file.read_text(encoding="utf-8"))
            if self.site_file.exists()
            else ""
        )

    def set_site(self, site: str, previous: str, sessions: Sessions) -> None:
        if site == self.site:
            return
        if previous != self.site:
            raise Problem("conflict")
        if previous:
            sessions.revoke_site(previous)
            self.tickets.revoke_site(previous)
        store(self.site_file, site)
        self.site = site

    def check(self, workspace: Workspace) -> None:
        if (
            workspace.url != SERVER
            or workspace.directory != FOLDER
            or workspace.account != self.account.account
            or (
                workspace.sync
                and (
                    workspace.sync.collector != COLLECTOR
                    or workspace.sync.credential_env != "AGL_COLLECTOR_KEY"
                )
            )
            or self.account.owner not in workspace.members
            or any(
                member != Member(user=name, write=name == self.account.owner)
                for name, member in workspace.members.items()
            )
        ):
            raise Problem("forbidden")

    def invite(self, user: str, site: str = "") -> str:
        if site and site != self.site:
            raise Problem("conflict")
        if user.lower() in {
            self.account.owner.lower(),
            MANAGER,
            "default",
            "root",
            COLLECTOR,
        }:
            raise Problem("invalid")
        return self.tickets.issue(user, site)

    def revoke(
        self, workspace: WorkspaceStore, sessions: Sessions, user: str, revision: str
    ) -> None:
        snapshot = workspace.current
        config = snapshot.workspace
        if revision != snapshot.revision or user not in config.members:
            raise Problem("conflict")
        if user == self.account.owner or config.members[user] != Member(user=user):
            raise Problem("forbidden")
        self.tickets.cancel(user)
        sessions.revoke_user(user)
        with client(self.account.manager_key.get_secret_value()) as admin:
            admin.acl_revoke(config.directory, "user:" + user)
        workspace.remove_member(revision, user)

    def accept(self, workspace: WorkspaceStore, user: str) -> str:
        """Only a valid invitation can create a read-only OpenViking user."""
        snapshot = workspace.current
        config = snapshot.workspace
        if user in config.members and config.members[user] != Member(user=user):
            raise Problem("forbidden")
        with client(self.account.manager_key.get_secret_value()) as admin:
            try:
                current = admin.admin_get_user(config.account, user)
            except NotFoundError:
                result = admin.admin_register_user(config.account, user)
            else:
                if current.get("role") != "user":
                    raise Problem("forbidden")
                result = admin.admin_regenerate_key(config.account, user)
            if user not in config.members:
                admin.acl_grant(config.directory, "user:" + user, "read")
                workspace.change(
                    snapshot.revision, lambda data: data["members"].update({user: {"user": user}})
                )
        return str(result["user_key"])
