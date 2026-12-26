"""Administrator-owned workspace policy. Only a credential reference belongs here."""

import re
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=48)]
Identity = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")]
Env = Annotated[str, Field(pattern=r"^[A-Z_][A-Z_0-9]*$")]
SHARED = "viking://resources"


class Problem(Exception):
    """A stable diagnostic code safe to show without request data."""


def relative(path: str) -> str:
    # Do not accept URI aliases, dot segments, escapes, or fragment/range syntax.
    for part in path.split("/"):
        if (
            not re.fullmatch(r"[\w ()+.,@-]+", part)
            or part.startswith((".", " "))
            or part.endswith((".", " "))
            or len(part.encode()) > 255
        ):
            raise Problem("invalid")
    return path


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Member(StrictModel):
    user: Identity
    private: bool = False
    write: bool = False


def trusted_origin(url: str) -> str:
    parsed = urlsplit(url)
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.port == 0
        or "\\" in url
        or not url.isascii()
        or any(ord(c) <= 32 for c in url)
    ):
        raise ValueError("Invalid endpoint")
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("TLS required")
    return url.rstrip("/")


Origin = Annotated[str, AfterValidator(trusted_origin)]
SourceKind = Literal["mem0", "ragflow", "dify", "langfuse"]


class Feed(StrictModel):
    """One sync scope shared by zero or more agent views."""

    kind: SourceKind
    url: Origin
    scope: str = Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,199}$")
    app: Identity | None = None
    since: str | None = None
    credential_env: Env
    readers: dict[Identity, Env]
    retention: Literal["sealed", "reference"]
    agents: list[Slug] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def normalize_agent(cls, data: Any) -> Any:
        """Read legacy single-agent settings without mutating the caller's configuration."""
        if not isinstance(data, dict) or "agent" not in data:
            return data
        if "agents" in data:
            raise ValueError("Use either agent or agents")
        data = dict(data)
        agent = data.pop("agent")
        data["agents"] = [] if agent is None else [agent]
        return data

    @property
    def agent(self) -> str | None:
        """Return the legacy agent name only when the binding is unambiguous."""
        return self.agents[0] if len(self.agents) == 1 else None

    @model_validator(mode="after")
    def source_options(self) -> "Feed":
        if len(set(self.agents)) != len(self.agents):
            raise ValueError("Duplicate agent in source")
        if (self.kind == "dify") != (self.app is not None):
            raise ValueError("Dify needs an application binding")
        if (self.kind == "langfuse") != (self.since is not None):
            raise ValueError("Langfuse needs a start time")
        if self.since is not None and datetime.fromisoformat(self.since).tzinfo is None:
            raise ValueError("Expected a timezone")
        return self

    def binding(self) -> tuple[str, str, str, str | None]:
        """Identify the upstream scope independently of its agent views."""
        return self.kind, self.url, self.scope, self.app


class Sync(StrictModel):
    collector: Identity
    credential_env: Env
    interval_seconds: int = Field(default=300, ge=1, le=86400)
    sources: dict[Slug, Feed] = Field(min_length=1)


class Workspace(StrictModel):
    workspace: Slug
    url: Origin
    account: Identity
    credential_env: Env
    directory: str
    members: dict[Identity, Member] = Field(min_length=1)
    sync: Sync | None = None

    def intake(self) -> Sync:
        if not self.sync:
            raise Problem("invalid")
        return self.sync

    @field_validator("directory")
    @classmethod
    def shared_folder(cls, directory: str) -> str:
        if not directory.startswith(SHARED + "/"):
            raise ValueError("Expected a shared subdirectory")
        relative(directory[len(SHARED) + 1 :])
        return directory

    @model_validator(mode="after")
    def unique_users(self) -> "Workspace":
        users = {member.user for member in self.members.values()}
        if len(users) != len(self.members):
            raise ValueError("Ambiguous member")
        if self.sync:
            feeds = list(self.sync.sources.values())
            if self.sync.collector in users or len({s.binding() for s in feeds}) != len(feeds):
                raise ValueError("Ambiguous collector or duplicate source")
            reserved = {self.credential_env, self.sync.credential_env}
            if len(reserved) < 2:
                raise ValueError("Collector needs a separate credential")
            for feed in feeds:
                credentials = {feed.credential_env, *feed.readers.values()}
                if (
                    feed.readers.keys() - self.members.keys()
                    or len(credentials) != len(feed.readers) + 1
                    or credentials & reserved
                ):
                    raise ValueError("Expected distinct scoped credentials for known members")
                reserved.update(credentials)
        return self
