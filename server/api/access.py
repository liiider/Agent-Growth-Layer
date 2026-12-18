from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from server.config import Settings, get_settings


def require_audit_access(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if not settings.audit_token:
        return
    expected = f"Bearer {settings.audit_token}".encode()
    if not compare_digest((authorization or "").encode(), expected):
        raise HTTPException(
            status_code=401,
            detail="Audit credentials required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
