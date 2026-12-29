"""Provision a new account only on the private loopback server in the local Compose project."""

import json
import os
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import httpx
from openviking_sdk import SyncHTTPClient
from openviking_sdk.errors import NotFoundError
from pydantic import SecretStr

from ..config import Identity, Member, Problem, StrictModel, Workspace
from .index import DIMENSION, MODEL

SERVER = "http://127.0.0.1:1933"
INDEX = "http://127.0.0.1:1934/v1"
MANAGER = "agl-manager"
COLLECTOR = "agl-collector"
FOLDER = "viking://resources/shared"
DATA = Path("/var/lib/agl")


class Account(StrictModel):
    account: Identity
    owner: Identity
    manager_key: SecretStr
    owner_key: SecretStr


def store(path: Path, content: str) -> None:
    """Publish a complete file with owner-only permissions on the private volume."""
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    Path(stream.name).replace(path)


def credentials(directory: Path) -> dict[str, Any]:
    path = directory / "ov.conf"
    if path.exists():
        return dict(json.loads(path.read_text(encoding="utf-8")))
    config = {
        "server": {
            "host": "127.0.0.1",
            "port": 1933,
            "auth_mode": "api_key",
            "root_api_key": secrets.token_urlsafe(48),
        },
        "storage": {"workspace": "/app/.openviking/data", "agfs": {"backend": "local"}},
        "embedding": {
            "dense": {
                "provider": "openai",
                "api_base": INDEX,
                "api_key": secrets.token_urlsafe(32),
                "model": MODEL,
                "dimension": DIMENSION,
                "encoding_format": "float",
            }
        },
        # 0.6.0 requires a VLM configuration at account creation. This profile
        # only saves text with deferred processing. There is no generation route.
        "vlm": {
            "provider": "openai",
            "model": "disabled",
            "api_key": secrets.token_urlsafe(32),
            "api_base": INDEX,
        },
        "enable_watch_scheduler": False,
    }
    store(path, json.dumps(config))
    return config


def owner_name(name: str) -> str:
    if re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,62}", name) and name.lower() not in {
        MANAGER,
        "root",
        "default",
        COLLECTOR,
    }:
        return name
    return "owner-" + secrets.token_hex(5)


@contextmanager
def client(key: str) -> Iterator[SyncHTTPClient]:
    sdk = SyncHTTPClient(
        url=SERVER, api_key=key, auth_mode="api_key", timeout=60, profile_enabled=False
    )
    sdk.initialize()
    try:
        yield sdk
    finally:
        sdk.close()


def collector_key(directory: Path, account: Account) -> str:
    """Give source history its own private user, never an invitation or shared-folder ACL."""
    path = directory / "collector.key"
    if not path.exists():
        with client(account.manager_key.get_secret_value()) as admin:
            result = admin.admin_register_user(account.account, COLLECTOR)
        store(path, result["user_key"])
    return path.read_text(encoding="utf-8")


def provision(directory: Path, root: str, name: str) -> None:
    """Only this one-shot job can read the root key. Studio gets a scoped account."""
    state = directory / "account.json"
    workspace = directory / "workspace.json"
    if state.exists():
        account = Account.model_validate_json(state.read_bytes())
    else:
        if workspace.exists():
            raise Problem("conflict")
        account_id = "local-" + secrets.token_hex(10)
        owner = owner_name(name)
        # Creation-time settings are HTTP-only in openviking-sdk 0.1.26.
        response = httpx.post(
            SERVER + "/api/v1/admin/accounts",
            headers={"X-API-Key": root},
            json={
                "account_id": account_id,
                "admin_user_id": MANAGER,
                "settings": {"acl": {"enabled": True}},
            },
            timeout=60,
            trust_env=False,
        )
        response.raise_for_status()
        manager_key = response.json()["result"]["user_key"]
        with client(manager_key) as admin:
            user = admin.admin_register_user(account_id, owner)
        account = Account(
            account=account_id,
            owner=owner,
            manager_key=SecretStr(manager_key),
            owner_key=SecretStr(user["user_key"]),
        )
        store(
            state,
            json.dumps(
                {
                    "account": account_id,
                    "owner": owner,
                    "manager_key": manager_key,
                    "owner_key": user["user_key"],
                }
            ),
        )
    if workspace.exists():
        return
    config = Workspace(
        workspace="local",
        account=account.account,
        url=SERVER,
        directory=FOLDER,
        credential_env="AGL_OV_KEY",
        members={account.owner: Member(user=account.owner, write=True)},
    )
    grants = [{"principal": "user:" + account.owner, "level": "manage"}]
    with client(account.manager_key.get_secret_value()) as admin:
        try:
            admin.stat(FOLDER)
        except NotFoundError:
            admin.mkdir(FOLDER, acl={"acl_mode": "restricted", "entries": grants})
        with client(root) as server:
            server.wait_processed(timeout=60)
        acl = admin.acl_get(FOLDER)
        if acl.get("acl_mode") != "restricted" or acl.get("effective_entries") != grants:
            raise Problem("forbidden")
    store(workspace, config.model_dump_json(indent=2))
