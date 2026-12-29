"""Short-lived opaque sessions. Only the service holds a member key between requests."""

import secrets
import threading
from collections import deque
from dataclasses import dataclass, field
from time import monotonic, time
from typing import Protocol

from ..config import Problem
from ..records import digest

COOKIE = "agl_session"
LIFETIME = 8 * 60 * 60
DEVICE_LIFETIME = 7 * 24 * 60 * 60


@dataclass(frozen=True)
class Session:
    user: str
    key: str = field(repr=False)
    expires: float
    site: str = ""
    remembered: bool = False


class DeviceStore(Protocol):
    def read(self) -> dict[str, Session]: ...
    def save(self, devices: dict[str, Session]) -> None: ...


class Sessions:
    """Single-process session store with bounded lifetime and login attempts."""

    def __init__(self, *, devices: DeviceStore | None = None) -> None:
        self.cookie = "agl_local_session" if devices else COOKIE
        self.devices = devices
        self._lock = threading.Lock()
        self._active = devices.read() if devices else {}
        self._attempts: deque[tuple[float, str]] = deque()

    def check_login(self, address: str) -> None:
        now = monotonic()
        with self._lock:
            while self._attempts and self._attempts[0][0] <= now - 60:
                self._attempts.popleft()
            if len(self._attempts) >= 300 or sum(ip == address for _, ip in self._attempts) >= 30:
                raise Problem("rate_limited")
            self._attempts.append((now, address))

    def _replace(self, active: dict[str, Session]) -> None:
        if self.devices:
            saved = {k: v for k, v in active.items() if v.remembered}
            if saved != {k: v for k, v in self._active.items() if v.remembered}:
                self.devices.save(saved)
        self._active = active

    def issue(
        self, user: str, key: str, previous: str, *, site: str = "", remember: bool = False
    ) -> str:
        if remember and not self.devices:
            raise Problem("forbidden")
        now = time()
        token = secrets.token_urlsafe(32)
        old = digest(previous)
        with self._lock:
            active = {k: v for k, v in self._active.items() if v.expires > now and k != old}
            if len(active) >= 4096:
                raise Problem("rate_limited")
            lifetime = DEVICE_LIFETIME if remember else LIFETIME
            active[digest(token)] = Session(user, key, now + lifetime, site, remember)
            self._replace(active)
        return token

    def get(self, token: str, site: str = "") -> Session:
        fingerprint = digest(token)
        with self._lock:
            session = self._active.get(fingerprint)
            if session is None or session.site != site:
                raise Problem("credentials")
            if session.expires <= time():
                self._replace({k: v for k, v in self._active.items() if k != fingerprint})
                raise Problem("credentials")
            return session

    def revoke(self, token: str) -> None:
        fingerprint = digest(token)
        with self._lock:
            self._replace({k: v for k, v in self._active.items() if k != fingerprint})

    def revoke_user(self, user: str) -> None:
        with self._lock:
            self._replace({k: v for k, v in self._active.items() if v.user != user})

    def revoke_site(self, site: str) -> None:
        with self._lock:
            self._replace({k: v for k, v in self._active.items() if v.site != site})
