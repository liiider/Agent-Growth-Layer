"""Read one authorized order. Only the configured fields cross the integration boundary."""

import os
import ssl
from pathlib import Path
from typing import Any, Literal, Self

import httpx
from agent_growth import ConflictError, NotFoundError
from agent_growth.project import MAX_REQUEST_SIZE, ProjectError, _plain, parse_object
from pydantic import AwareDatetime, Field, model_validator

from server.models.context import Body, Member, ShortText
from server.models.standard import Code, Record
from server.models.tracking import Identifier


def local_json(path: Path) -> dict[str, Any]:
    _plain(path)
    with path.open("rb") as stream:
        return parse_object(stream.read(MAX_REQUEST_SIZE + 1).decode("utf-8"))


def _credential() -> str:
    token = os.environ.get("AGL_CONTEXT_TOKEN", "")
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise ProjectError("Configure a valid AGL_CONTEXT_TOKEN on the host.")
    return token


class Row(Record):
    workspace: Code
    workflow: Code
    actor: Code
    role: Code
    subject: Identifier
    allowed: bool = Field(strict=True)
    grant: Identifier
    version: Identifier
    rules: Identifier
    valid_until: AwareDatetime
    progress: Body
    fact: Body
    rule: ShortText
    hold: bool = Field(strict=True)
    action: ShortText | None = None
    basis: Body | None = None
    guide: dict[str, Any] | None = None


class Profile(Record):
    version: Literal[1]
    source: Literal["json", "https"]
    workspace: Code
    workflow: Code
    actor: Code
    role: Code
    subjects: tuple[Identifier, ...] = Field(min_length=1, max_length=1024)
    budget: int = Field(strict=True, ge=64, le=65536)
    fields: dict[str, str]

    @model_validator(mode="after")
    def mapping(self) -> Self:
        keys = set(Row.model_fields)
        if (set(self.fields) - keys or keys - self.fields.keys() - {"guide"}
                or any(not all(path.split(".")) or len(path) > 256
                       for path in self.fields.values())):
            raise ValueError("Invalid field mapping.")
        return self

    def member(self) -> Member:
        return Member(workspace=self.workspace, actor=self.actor, role=self.role,
                      workflows=(self.workflow,), subjects=self.subjects)

    def project(self, data: dict[str, Any], subject: str) -> Row:
        fields: dict[str, object] = {}
        for key, path in self.fields.items():
            value: Any = data
            for part in path.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            fields[key] = value
        # Check identity before validating or disclosing anything about the remaining fields.
        if fields["allowed"] is not True or any(
            fields[k] != v for k, v in (
                ("workspace", self.workspace), ("workflow", self.workflow),
                ("actor", self.actor), ("role", self.role), ("subject", subject),
            )
        ):
            raise NotFoundError("Work unavailable.")
        return Row.model_validate(fields)


class Source:
    """The operator supplies one HTTPS endpoint and its credential outside the editable mapping."""

    def __init__(self, root: Path, transport: httpx.BaseTransport | None = None):
        self.root = root
        self.transport = transport
        _plain(root, folder=True)
        self.profile = Profile.model_validate(local_json(root / "config.json"))
        self.member = self.profile.member()
        self.endpoint = ""
        self.verify: ssl.SSLContext | bool = True
        if self.profile.source == "https":
            try:
                url = httpx.URL(os.environ.get("AGL_CONTEXT_URL", ""))
            except httpx.InvalidURL:
                raise ProjectError("Invalid AGL_CONTEXT_URL.") from None
            if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
                raise ProjectError("Configure a fixed HTTPS endpoint in AGL_CONTEXT_URL.")
            _credential()
            self.endpoint = str(url)
            ca_file = os.environ.get("AGL_CONTEXT_CA_FILE")
            if ca_file is not None:
                try:
                    if not Path(ca_file).is_absolute():
                        raise ValueError
                    self.verify = ssl.create_default_context(cafile=ca_file)
                except (ValueError, OSError):
                    raise ProjectError("Check the host's AGL_CONTEXT_CA_FILE bundle.") from None

    def _remote(self, subject: str) -> dict[str, Any]:
        headers = {"Authorization": "Bearer " + _credential(), "Accept": "application/json",
                   "Accept-Encoding": "identity"}
        try:
            with httpx.Client(verify=self.verify, timeout=5, follow_redirects=False,
                              trust_env=False, transport=self.transport) as client, client.stream(
                "GET", self.endpoint, headers=headers, params={"subject": subject},
            ) as response:
                if response.status_code in (401, 403, 404):
                    raise NotFoundError("Work unavailable.")
                mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if (response.status_code != 200 or mime != "application/json"
                        or response.headers.get("content-encoding", "identity") != "identity"):
                    raise ValueError("Expected uncompressed JSON.")
                raw = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    if len(raw) + len(chunk) > MAX_REQUEST_SIZE:
                        raise ValueError("Oversize response.")
                    raw.extend(chunk)
                return parse_object(raw.decode("utf-8"))
        except httpx.HTTPError:
            raise ConflictError("Current source unavailable.") from None

    def load(self, subject: str) -> Row:
        if not self.member.allows(self.profile.workflow, subject):
            raise NotFoundError("Work unavailable.")
        if Profile.model_validate(local_json(self.root / "config.json")) != self.profile:
            raise ConflictError("Configuration changed. Restart the host.")
        if self.profile.source == "https":
            raw = self._remote(subject)
        else:
            raw = local_json(self.root / "orders.json").get(subject)
        if not isinstance(raw, dict):
            raise NotFoundError("Work unavailable.")
        return self.profile.project(raw, subject)
