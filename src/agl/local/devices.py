"""Opt-in reader sessions for a trusted browser in the local Docker workspace."""

import re
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from ..config import Problem, trusted_origin
from ..server.auth import Session
from .bootstrap import store

SAVED = TypeAdapter(dict[str, Session])


def reader_origin(value: str) -> str:
    """Accept one browser origin. Studio never contacts it or trusts forwarded headers."""
    if not value:
        return ""
    parsed = urlsplit(trusted_origin(value))
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or len(host) > 253
        or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in host.split(".")
        )
        or parsed.netloc.endswith(":")
        or any(mark in value for mark in "?#")
    ):
        raise ValueError("Expected an HTTPS origin")
    port = f":{parsed.port}" if parsed.port and parsed.port != 443 else ""
    return "https://" + host + port


class Devices:
    """Keep only opted-in readers and token digests in the owner-only volume."""

    def __init__(self, directory: Path, owner: str) -> None:
        self.path = directory / "devices.json"
        self.owner = owner

    def read(self) -> dict[str, Session]:
        if not self.path.exists():
            return {}
        devices = SAVED.validate_json(self.path.read_bytes(), strict=True)
        self._check(devices)
        return devices

    def save(self, devices: dict[str, Session]) -> None:
        self._check(devices)
        store(self.path, SAVED.dump_json(devices).decode())

    def _check(self, devices: dict[str, Session]) -> None:
        if any(
            session.user == self.owner
            or not session.remembered
            or session.site != reader_origin(session.site)
            or not re.fullmatch("[0-9a-f]{64}", fingerprint)
            for fingerprint, session in devices.items()
        ):
            raise Problem("forbidden")
