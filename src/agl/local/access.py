"""One-use sign-in grants for the operator and invited readers."""

import secrets
import threading
import time
from pathlib import Path

from openviking_sdk.errors import NotFoundError

from ..config import Member, Problem, Workspace
from ..records import digest
from ..server.config import WorkspaceStore
from .bootstrap import FOLDER, MANAGER, SERVER, Account, client, store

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


class Tickets:
    """Pending invitations hold no personal keys and grant no access until redeemed."""

    def __init__(self) -> None:
        self.pending: dict[str, tuple[str, float]] = {}

    def issue(self, user: str) -> str:
        now = time.monotonic()
        self.pending = {
            name: item for name, item in self.pending.items() if item[1] > now and name != user
        }
        if len(self.pending) >= 64:
            raise Problem("rate_limited")
        token = secrets.token_urlsafe(32)
        self.pending[user] = (digest(token), now + INVITATION_TTL)
        return token

    def take(self, token: str) -> str:
        value = digest(token)
        for user, (expected, expires) in self.pending.items():
            if secrets.compare_digest(value, expected) and expires > time.monotonic():
                self.pending.pop(user)
                return user
        raise Problem("credentials")


class LocalAccess:
    def __init__(self, account: Account, directory: Path):
        self.account = account
        self.launch = Launch(directory)
        self.tickets = Tickets()
        self.lock = threading.Lock()

    def check(self, workspace: Workspace) -> None:
        if (
            workspace.url != SERVER
            or workspace.directory != FOLDER
            or workspace.account != self.account.account
            or workspace.sync
            or self.account.owner not in workspace.members
            or any(
                member != Member(user=name, write=name == self.account.owner)
                for name, member in workspace.members.items()
            )
        ):
            raise Problem("forbidden")

    def invite(self, user: str) -> str:
        if user.lower() in {
            self.account.owner.lower(),
            MANAGER,
            "default",
            "root",
            "agl-collector",
        }:
            raise Problem("invalid")
        return self.tickets.issue(user)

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
