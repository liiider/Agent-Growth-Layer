from __future__ import annotations

from typing import Any

import httpx


def optional_fields(**values: Any) -> dict[str, Any]:
    """Keep explicit empty confirmations distinct from unknown injection."""
    return {key: value for key, value in values.items() if value is not None}


class HttpResource:
    def __init__(self, base_url: str, timeout: float, *, audit_token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._audit_token = audit_token

    def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        headers: dict[str, Any] = {}
        if self._audit_token:
            headers["headers"] = {"Authorization": f"Bearer {self._audit_token}"}
        response = httpx.request(
            method,
            f"{self.base_url}{path}",
            json=json,
            params=params,
            timeout=self.timeout,
            **headers,
        )
        response.raise_for_status()
        return response.json()
