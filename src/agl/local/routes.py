"""Local-only first share, with no user-supplied endpoints or credential references."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field, SecretStr

from ..config import Problem, StrictModel
from ..server.dependencies import CurrentMember, Service, require_admin, success
from ..server.routers.session import sign_in
from .access import INVITATION_TTL, LocalAccess
from .sharing import Publication, publish

router = APIRouter(prefix="/local")
owner = [Depends(require_admin)]


def get_local(studio: Service) -> LocalAccess:
    if studio.local is None:
        raise Problem("forbidden")
    return studio.local


Local = Annotated[LocalAccess, Depends(get_local)]


class Code(StrictModel):
    token: SecretStr = Field(min_length=32, max_length=128)


class Reader(StrictModel):
    user: str = Field(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_-]{0,47}$")


@router.post("/open")
def open_workspace(
    body: Code, request: Request, response: Response, studio: Service, local: Local
) -> dict[str, Any]:
    studio.sessions.check_login(request.client.host if request.client else "local")
    with local.lock:
        local.launch.consume(body.token.get_secret_value())
        account = local.account
        return sign_in(
            account.owner_key.get_secret_value(), request, response, studio, account.owner
        )


@router.get("/readers", dependencies=owner)
def readers(studio: Service, local: Local) -> dict[str, Any]:
    with local.lock:
        snapshot = studio.store.current
        return success(
            {
                "readers": [
                    name for name in snapshot.workspace.members if name != local.account.owner
                ],
                "revision": snapshot.revision,
            }
        )


@router.post("/invite", dependencies=owner)
def invite(body: Reader, local: Local) -> dict[str, Any]:
    with local.lock:
        return success({"token": local.invite(body.user), "expires_in": INVITATION_TTL})


@router.post("/join")
def join(
    body: Code, request: Request, response: Response, studio: Service, local: Local
) -> dict[str, Any]:
    studio.sessions.check_login(request.client.host if request.client else "local")
    with local.lock:
        user = local.tickets.take(body.token.get_secret_value())
        key = local.accept(studio.store, user)
        studio.sessions.revoke_user(user)
        return sign_in(key, request, response, studio, user)


class Upload(Publication):
    revision: str = Field(min_length=1, max_length=64)


@router.post("/publish", dependencies=owner)
def publish_file(
    body: Upload, conn: CurrentMember, local: Local, studio: Service
) -> dict[str, Any]:
    with local.lock:
        if studio.store.current.revision != body.revision or conn.config is not studio.workspace:
            raise Problem("conflict")
        return success(publish(conn, body))
