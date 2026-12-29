"""Short-lived opaque sessions. Only the service holds a member key between requests."""

import secrets
import threading
from collections import deque
from dataclasses import dataclass, field
from time import monotonic

from ..config import Problem

COOKIE = "agl_session"
LIFETIME = 8 * 60 * 60


@dataclass(frozen=True)
class Session:
    user: str
    key: str = field(repr=False)
    expires: float


class Sessions:
    """Single-process session store with bounded lifetime and login attempts."""

    def __init__(self, *, local: bool = False) -> None:
        self.cookie = "agl_local_session" if local else COOKIE
        self._lock = threading.Lock()
        self._active: dict[str, Session] = {}
        self._attempts: deque[tuple[float, str]] = deque()

    def check_login(self, address: str) -> None:
        now = monotonic()
        with self._lock:
            while self._attempts and self._attempts[0][0] <= now - 60:
                self._attempts.popleft()
            if len(self._attempts) >= 300 or sum(ip == address for _, ip in self._attempts) >= 30:
                raise Problem("rate_limited")
            self._attempts.append((now, address))

    def issue(self, user: str, key: str, previous: str) -> str:
        now = monotonic()
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._active.pop(previous, None)
            self._active = {k: v for k, v in self._active.items() if v.expires > now}
            if len(self._active) >= 4096:
                raise Problem("rate_limited")
            self._active[token] = Session(user, key, now + LIFETIME)
        return token

    def get(self, token: str) -> Session:
        with self._lock:
            session = self._active.get(token)
            if session is None or session.expires <= monotonic():
                self._active.pop(token, None)
                raise Problem("credentials")
            return session

    def revoke(self, token: str) -> None:
        with self._lock:
            self._active.pop(token, None)

    def revoke_user(self, user: str) -> None:
        with self._lock:
            self._active = {k: v for k, v in self._active.items() if v.user != user}
