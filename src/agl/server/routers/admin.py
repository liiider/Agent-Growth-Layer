"""Configuration and source controls reserved to the pinned workspace administrator."""

from os import getenv
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from ...config import Env, Identity, Problem, Slug, StrictModel
from ...feeds.knowledge import datasets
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
            "endpoint": config.url,
            "account": config.account,
            "collector_ready": bool(
                getenv(config.sync.credential_env if config.sync else "AGL_COLLECTOR_KEY")
            ),
            "links": list(studio.links.values()),
            "coverage": COVERAGE,
            "sources": {
                name: {**feed.model_dump(), "options": reader_options(feed, studio.links)}
                for name, feed in feeds.items()
            },
        }
    )


@router.get("/links/{name}/datasets")
def list_datasets(
    name: Slug, studio: Service, page: Annotated[int, Query(ge=1, le=100000)] = 1
) -> dict[str, Any]:
    link = studio.links.get(name)
    if not link or link.kind != "ragflow" or not link.admin_reader:
        raise Problem("forbidden")
    sync = studio.workspace.sync
    if sync and any(f.credential_env == link.credential_env for f in sync.sources.values()):
        raise Problem("conflict")
    return success(datasets(link.url, link.admin_reader, page))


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


def check_readers(studio: Service, readers: dict[str, str], options: list[str]) -> None:
    """A designated admin credential must never become a different member's grant."""
    if set(readers.values()) - set(options):
        raise Problem("invalid")
    pinned = {link.admin_reader for link in studio.links.values() if link.admin_reader}
    for name, ref in readers.items():
        member = studio.workspace.members.get(name)
        if ref in pinned and (not member or member.user != studio.settings.admin_user):
            raise Problem("forbidden")


@router.post("/sources")
def add_source(body: SourceRequest, studio: Service) -> dict[str, Any]:
    link = studio.links.get(body.link)
    if link is None:
        raise Problem("invalid")
    check_readers(studio, body.readers, link.readers)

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
        check_readers(studio, body.readers, options)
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
