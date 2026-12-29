"""Host-owned endpoints and the editable, CLI-compatible workspace."""

import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from pydantic import Field, ValidationError

from ..config import (
    Env,
    Feed,
    Identity,
    Member,
    Origin,
    Problem,
    Slug,
    SourceKind,
    StrictModel,
    Workspace,
)
from ..connection import secret
from ..records import digest


class SetupError(ValueError):
    """Only include setting names in operator diagnostics, never their submitted values."""

    def __init__(self, *names: str):
        super().__init__(", ".join(names))


class ServerConfig(StrictModel):
    """Pin the public origin and administrative principal outside the browser."""

    origin: Origin
    admin_user: Identity
    collector: Identity
    interval_seconds: int = Field(ge=1, le=86400)

    @classmethod
    def from_env(cls, origin: str) -> "ServerConfig":
        try:
            return cls(
                origin=origin,
                admin_user=os.environ.get("AGL_ADMIN_USER", ""),
                collector=os.environ.get("AGL_COLLECTOR", "agl-collector"),
                interval_seconds=int(os.environ.get("AGL_INTERVAL_SECONDS", "300")),
            )
        except ValidationError as exc:
            raise SetupError(*("AGL_" + str(e["loc"][0]).upper() for e in exc.errors())) from None
        except ValueError:
            raise SetupError("AGL_INTERVAL_SECONDS") from None


class Link(StrictModel):
    """One operator-approved credential bundle bound to a specific service origin."""

    name: Slug
    kind: SourceKind
    url: Origin
    credential_env: Env
    readers: list[Env]
    admin_reader: Env | None = None


def configured_links() -> dict[str, Link]:
    """Expose references only. Never use an environment name supplied by an HTTP client."""
    links = {}
    for key, value in os.environ.items():
        match = re.fullmatch(r"AGL_LINK_([A-Z0-9]+)", key)
        if not match:
            continue
        slot = match[1]
        prefix = f"AGL_{slot}_"
        sync = prefix + "SYNC"
        if not os.getenv(sync):
            raise SetupError(sync)
        refs = sorted(k for k, v in os.environ.items() if k.startswith(prefix + "READ_") and v)
        admin_ref = prefix + "ADMIN_READER"
        reader = os.getenv(admin_ref) or None
        if reader and reader not in refs:
            raise SetupError(admin_ref)
        # A new variable name cannot turn the owner or collector key into a reader key.
        used = {os.environ[sync]}
        for ref in sorted(refs, key=lambda name: name != reader):
            field = admin_ref if ref == reader else ref
            try:
                credential = secret(ref)
            except Problem:
                raise SetupError(field) from None
            if credential in used:
                raise SetupError(field)
            used.add(credential)
        try:
            kind, url = value.split()
            link = Link.model_validate(
                {
                    "name": slot.lower(),
                    "kind": kind,
                    "url": url,
                    "credential_env": sync,
                    "readers": refs,
                    "admin_reader": reader,
                }
            )
        except ValueError:
            raise SetupError(key) from None
        links[link.name] = link
    return links


def reader_options(feed: Feed, links: dict[str, Link]) -> list[str]:
    """Keep existing bindings available and allow additions from the same trusted link."""
    refs = set(feed.readers.values())
    for link in links.values():
        if (link.kind, link.url, link.credential_env) == (
            feed.kind,
            feed.url,
            feed.credential_env,
        ):
            refs.update(link.readers)
    return sorted(refs)


def check_link_bindings(workspace: Workspace, links: dict[str, Link], admin_user: str) -> None:
    """Do not send a reassigned host credential to an endpoint saved in an older workspace."""
    if not workspace.sync:
        return
    origins = {
        ref: (link.kind, link.url)
        for link in links.values()
        for ref in (link.credential_env, *link.readers)
    }
    pinned = {link.admin_reader for link in links.values() if link.admin_reader}
    for feed in workspace.sync.sources.values():
        for member, reader in feed.readers.items():
            if reader in pinned and workspace.members[member].user != admin_user:
                raise Problem("invalid")
        for ref in (feed.credential_env, *feed.readers.values()):
            if ref in origins and origins[ref] != (feed.kind, feed.url):
                raise Problem("invalid")


def bootstrap(settings: ServerConfig) -> Workspace:
    """Create a minimal first workspace without requesting any OpenViking root credential."""
    name = os.environ.get("AGL_WORKSPACE_NAME", "support")
    if settings.admin_user == settings.collector:
        raise SetupError("AGL_ADMIN_USER", "AGL_COLLECTOR")
    try:
        return Workspace(
            workspace=name,
            url=os.environ.get("AGL_OV_URL", ""),
            account=os.environ.get("AGL_ACCOUNT", ""),
            credential_env="AGL_OV_KEY",
            directory=os.environ.get("AGL_DIRECTORY", "viking://resources/" + name),
            members={settings.admin_user: Member(user=settings.admin_user)},
        )
    except ValidationError as exc:
        names = {
            "url": "AGL_OV_URL",
            "workspace": "AGL_WORKSPACE_NAME",
            "account": "AGL_ACCOUNT",
            "directory": "AGL_DIRECTORY",
        }
        raise SetupError(*(names[str(e["loc"][0])] for e in exc.errors())) from None
    except Problem:
        raise SetupError("AGL_DIRECTORY") from None


@dataclass(frozen=True)
class Snapshot:
    workspace: Workspace
    revision: str


class WorkspaceStore:
    """Single-writer configuration. Publish a complete, validated snapshot after persistence."""

    def __init__(self, path: Path, settings: ServerConfig):
        self.path = path
        self.lock = threading.Lock()
        if path.exists():
            raw = path.read_text(encoding="utf-8")
            config = Workspace.model_validate_json(raw)
        else:
            config = bootstrap(settings)
            raw = config.model_dump_json(indent=2)
            with path.open("x", encoding="utf-8", newline="") as target:
                target.write(raw)
        if settings.admin_user not in {member.user for member in config.members.values()}:
            raise SetupError("AGL_ADMIN_USER")
        self.current = Snapshot(config, digest(raw))

    def remove_member(self, revision: str, name: str) -> None:
        """Withdraw the member's source grants in the same snapshot as their membership."""

        def edit(data: dict[str, Any]) -> None:
            data["members"].pop(name)
            if data["sync"]:
                for feed in data["sync"]["sources"].values():
                    feed["readers"].pop(name, None)

        self.change(revision, edit)

    def change(self, revision: str, edit: Callable[[dict[str, Any]], None]) -> Snapshot:
        """Reject stale form submissions instead of losing a concurrent administrator's edits."""
        with self.lock:
            if revision != self.current.revision or revision != digest(
                self.path.read_text(encoding="utf-8")
            ):
                raise Problem("conflict")
            data = self.current.workspace.model_dump()
            edit(data)
            config = Workspace.model_validate(data)
            raw = config.model_dump_json(indent=2)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", dir=self.path.parent, delete=False
            ) as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            Path(stream.name).replace(self.path)
            self.current = Snapshot(config, digest(raw))
            return self.current
