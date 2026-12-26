"""Configuration and source controls reserved to the pinned workspace administrator."""

from typing import Any, Literal

from fastapi import APIRouter, Depends

from ...config import Env, Identity, Problem, Slug, StrictModel
from ...intake import COVERAGE
from ..config import reader_options
from ..dependencies import Service, require_admin, success

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


class MemberRequest(StrictModel):
    revision: str
    name: Identity
    user: Identity


class AccessRequest(StrictModel):
    revision: str
    agents: list[Slug]
    readers: dict[Identity, Env]


class SourceRequest(AccessRequest):
    name: Slug
    link: Slug
    scope: str
    retention: Literal["sealed", "reference"]
    app: Identity | None = None
    since: str | None = None


@router.get("/workspace")
def workspace(studio: Service) -> dict[str, Any]:
    snapshot = studio.store.current
    config = snapshot.workspace
    feeds = config.sync.sources if config.sync else {}
    return success(
        {
            "revision": snapshot.revision,
            "name": config.workspace,
            "directory": config.directory,
            "interval": (
                config.sync.interval_seconds if config.sync else studio.settings.interval_seconds
            ),
            "members": {name: member.user for name, member in config.members.items()},
            "admin_user": studio.settings.admin_user,
            "links": list(studio.links.values()),
            "coverage": COVERAGE,
            "sources": {
                name: {**feed.model_dump(), "options": reader_options(feed, studio.links)}
                for name, feed in feeds.items()
            },
        }
    )


@router.get("/status")
def status(studio: Service) -> dict[str, Any]:
    sync = studio.workspace.sync
    return success({name: studio.status(name) for name in sync.sources} if sync else {})


@router.post("/members")
def add_member(body: MemberRequest, studio: Service) -> dict[str, Any]:
    def edit(data: dict[str, Any]) -> None:
        if body.name in data["members"]:
            raise Problem("conflict")
        if not data["sync"] and body.user == studio.settings.collector:
            raise Problem("invalid")
        data["members"][body.name] = {"user": body.user}

    studio.store.change(body.revision, edit)
    return success()


@router.delete("/members/{name}")
def remove_member(name: Identity, revision: str, studio: Service) -> dict[str, Any]:
    member = studio.workspace.members.get(name)
    if member is None:
        raise Problem("not_visible")
    if member.user == studio.settings.admin_user:
        raise Problem("forbidden")

    def edit(data: dict[str, Any]) -> None:
        data["members"].pop(name)
        if data["sync"]:
            for feed in data["sync"]["sources"].values():
                feed["readers"].pop(name, None)

    studio.store.change(revision, edit)
    studio.sessions.revoke_user(member.user)
    return success()


@router.post("/sources")
def add_source(body: SourceRequest, studio: Service) -> dict[str, Any]:
    link = studio.links.get(body.link)
    if link is None or set(body.readers.values()) - set(link.readers):
        raise Problem("invalid")

    def edit(data: dict[str, Any]) -> None:
        if not data["sync"]:
            data["sync"] = {
                "collector": studio.settings.collector,
                "credential_env": "AGL_COLLECTOR_KEY",
                "interval_seconds": studio.settings.interval_seconds,
                "sources": {},
            }
        feeds = data["sync"]["sources"]
        if body.name in feeds:
            raise Problem("conflict")
        feeds[body.name] = {
            **body.model_dump(exclude={"name", "link", "revision"}),
            "kind": link.kind,
            "url": link.url,
            "credential_env": link.credential_env,
        }

    studio.store.change(body.revision, edit)
    studio.start()
    return success()


@router.put("/sources/{name}")
def update_access(name: Slug, body: AccessRequest, studio: Service) -> dict[str, Any]:
    def edit(data: dict[str, Any]) -> None:
        sync = studio.workspace.sync
        if not sync or name not in sync.sources:
            raise Problem("not_visible")
        options = reader_options(sync.sources[name], studio.links)
        if set(body.readers.values()) - set(options):
            raise Problem("invalid")
        data["sync"]["sources"][name].update(agents=body.agents, readers=body.readers)

    studio.store.change(body.revision, edit)
    return success()


@router.post("/sources/{name}/{action}")
def control(
    name: Slug,
    action: Literal["pause", "resume", "disable", "sync"],
    studio: Service,
) -> dict[str, Any]:
    studio.control(name, action)
    return success()
