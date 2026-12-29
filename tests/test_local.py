"""A real local workspace is opt-in. Ordinary Studio must stay isolated."""

import json
import os
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from agl.config import Member, Problem, Workspace
from agl.local.access import Launch, LocalAccess, Tickets
from agl.local.bootstrap import FOLDER, SERVER, Account, collector_key, credentials, owner_name
from agl.local.index import vector
from agl.local.sharing import Publication
from agl.server.app import create_app


def test_setup_uses_separate_random_credentials_and_keeps_the_existing_install(tmp_path):
    config = credentials(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    assert config == credentials(tmp_path)
    assert config["server"]["auth_mode"] == "api_key"
    assert config["server"]["root_api_key"] != credentials(other)["server"]["root_api_key"]
    assert config["embedding"]["dense"]["api_base"].startswith("http://127.0.0.1:")
    assert config["vlm"]["api_base"].startswith("http://127.0.0.1:")
    assert owner_name("riley-3") == "riley-3"
    assert owner_name("a/b").startswith("owner-")


def test_directory_vectors_follow_the_text_and_work_without_model_credentials():
    assert vector("Handbook") == vector("handbook")
    assert vector("退换货") != vector("售后")
    assert sum(value * value for value in vector("值班手册")) == pytest.approx(1)


def test_launch_code_is_short_lived_single_use_and_only_a_digest_is_stored(tmp_path):
    launch = Launch(tmp_path)
    first = launch.issue()
    assert first not in (tmp_path / "launch").read_text()
    ticket = launch.issue()
    with pytest.raises(Problem, match="credentials"):
        launch.consume(first)
    launch.consume(ticket)
    with pytest.raises(Problem, match="credentials"):
        launch.consume(ticket)
    expired = launch.issue()
    os.utime(tmp_path / "launch", (1, 1))
    with pytest.raises(Problem, match="credentials"):
        launch.consume(expired)


def test_local_access_only_allows_one_owner_and_individual_readers(tmp_path):
    account = Account(account="team", owner="lin", manager_key="admin", owner_key="user")
    local = LocalAccess(account, tmp_path)
    workspace = Workspace(
        workspace="local",
        account=account.account,
        url=SERVER,
        directory=FOLDER,
        credential_env="AGL_OV_KEY",
        members={"lin": Member(user="lin", write=True), "sam": Member(user="sam")},
    )
    local.check(workspace)
    for member in (Member(user="sam", write=True), Member(user="another")):
        workspace.members["sam"] = member
        with pytest.raises(Problem, match="forbidden"):
            local.check(workspace)


def test_reissuing_a_reader_invitation_invalidates_the_previous_one():
    tickets = Tickets()
    first = tickets.issue("taylor")
    other = tickets.issue("jordan")
    second = tickets.issue("taylor")
    with pytest.raises(Problem, match="credentials"):
        tickets.take(first)
    assert tickets.take(second) == "taylor"
    with pytest.raises(Problem, match="credentials"):
        tickets.take(second)
    assert tickets.take(other) == "jordan"


def test_local_collector_is_created_once_and_never_joins_the_shared_folder(tmp_path, monkeypatch):
    account = Account(account="team", owner="lin", manager_key="manager", owner_key="owner")
    sdk = Mock()
    sdk.admin_register_user.return_value = {"user_key": "private-collector"}
    monkeypatch.setattr("agl.local.bootstrap.client", lambda _: nullcontext(sdk))
    assert (
        collector_key(tmp_path, account) == collector_key(tmp_path, account) == "private-collector"
    )
    sdk.admin_register_user.assert_called_once_with("team", "agl-collector")
    sdk.acl_grant.assert_not_called()


def test_local_sources_keep_invited_readers_and_revoke_their_grants(lab, tmp_path, monkeypatch):
    account = Account(
        account="company", owner="alice", manager_key="manager", owner_key="test-alice"
    )
    access = LocalAccess(account, tmp_path)
    path = tmp_path / "workspace.json"
    workspace = Workspace(
        workspace="local",
        account=account.account,
        url=SERVER,
        directory=FOLDER,
        credential_env="AGL_OV_KEY",
        members={"alice": Member(user="alice", write=True), "bob": Member(user="bob")},
    )
    path.write_text(workspace.model_dump_json(), encoding="utf-8")
    monkeypatch.setenv("AGL_ADMIN_USER", "alice")
    monkeypatch.setattr("agl.server.service.Studio.start", lambda _: None)
    monkeypatch.setattr("agl.local.access.client", lambda _: nullcontext(Mock()))
    origin = "http://127.0.0.1:8767"
    headers = {"Origin": origin, "X-AGL-Request": "studio"}

    def local_app():
        return create_app(path, origin=origin, local=access)

    with TestClient(local_app(), base_url=origin, headers=headers) as client:
        assert client.get("/api/v1/admin/workspace").status_code in (404, 405)

    monkeypatch.setenv("AGL_LINK_MANUAL", "ragflow https://ragflow.example.org")
    monkeypatch.setenv("AGL_MANUAL_SYNC", "test-ragflow-sync")
    monkeypatch.setenv("AGL_MANUAL_READ_BOB", "test-ragflow-bob")
    monkeypatch.setenv("AGL_COLLECTOR_KEY", "test-agl-collector")
    with TestClient(local_app(), base_url=origin, headers=headers) as client:
        owner = client.post("/api/v1/local/open", json={"token": access.launch.issue()})
        assert owner.json()["result"]["sources"]
        config = client.get("/api/v1/admin/workspace").json()["result"]
        assert config["members"] == {"alice": "alice", "bob": "bob"}
        assert config["collector_ready"] and "test-" not in json.dumps(config)
        assert client.post("/api/v1/admin/members", json={}).status_code in (404, 405)
        response = client.post(
            "/api/v1/admin/sources",
            json={
                "revision": config["revision"],
                "name": "docs",
                "link": "manual",
                "scope": "policies",
                "agents": ["support"],
                "readers": {"bob": "AGL_MANUAL_READ_BOB"},
                "retention": "sealed",
            },
        )
        assert response.status_code == 200
        assert "test-" not in path.read_text(encoding="utf-8")

    with TestClient(local_app(), base_url=origin, headers=headers) as client:
        client.post("/api/v1/local/open", json={"token": access.launch.issue()})
        config = client.get("/api/v1/admin/workspace").json()["result"]
        assert config["sources"]["docs"]["readers"] == {"bob": "AGL_MANUAL_READ_BOB"}
        assert client.post(
            "/api/v1/local/revoke", json={"revision": config["revision"], "user": "bob"}
        ).is_success
        changed = client.get("/api/v1/admin/workspace").json()["result"]
        assert changed["sources"]["docs"]["readers"] == {}
        assert changed["members"] == {"alice": "alice"}


@pytest.mark.parametrize("title", ["../private", ".acl", "other/file", "trick.agl.json", "a%2fb"])
def test_no_arbitrary_resource_paths(title):
    with pytest.raises((ValueError, Problem)):
        Publication(name=title, content="text")


def test_existing_install_does_not_expose_local_setup(lab, tmp_path: Path, monkeypatch):
    path = tmp_path / "workspace.json"
    path.write_text(json.dumps(lab.config), encoding="utf-8")
    monkeypatch.setenv("AGL_ADMIN_USER", "alice-ov")
    origin = "http://127.0.0.1:8765"
    with TestClient(create_app(path, origin=origin), base_url=origin) as client:
        assert client.get("/api/v1/profile").json()["result"] == {"local": False}
        for endpoint in ("open", "invite", "join", "publish"):
            response = client.post(
                "/api/v1/local/" + endpoint, headers={"Origin": origin, "X-AGL-Request": "studio"}
            )
            assert response.status_code in (404, 405)
