"""Administrator-owned workspace policy. Only a credential reference belongs here."""

import re
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=48)]
Identity = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")]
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


class Workspace(StrictModel):
    workspace: Slug
    url: str
    account: Identity
    credential_env: str = Field(pattern=r"^[A-Z_][A-Z_0-9]*$")
    directory: str
    members: dict[Identity, Member] = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def trusted_origin(cls, url: str) -> str:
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

    @field_validator("directory")
    @classmethod
    def shared_folder(cls, directory: str) -> str:
        if not directory.startswith(SHARED + "/"):
            raise ValueError("Expected a shared subdirectory")
        relative(directory[len(SHARED) + 1 :])
        return directory

    @model_validator(mode="after")
    def unique_users(self) -> "Workspace":
        if len({member.user for member in self.members.values()}) != len(self.members):
            raise ValueError("Ambiguous member")
        return self
