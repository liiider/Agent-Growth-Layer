"""Invitation and device lifetimes are scoped to a single reader and origin."""

import json

import pytest
from fastapi.testclient import TestClient

from agl.config import Member, Problem, Workspace
from agl.local.access import LocalAccess, Tickets
from agl.local.bootstrap import FOLDER, SERVER, Account
from agl.local.devices import Devices, reader_origin
from agl.server.app import create_app
from agl.server.auth import Sessions

SITE = "https://studio.example.net:8443"


def test_alternate_host_only_serves_reader_routes_while_enabled(tmp_path, monkeypatch):
    account = Account(account="team", owner="lin", manager_key="admin", owner_key="owner")
    access = LocalAccess(account, tmp_path)
    monkeypatch.setenv("AGL_ADMIN_USER", account.owner)
    path = tmp_path / "workspace.json"
    config = Workspace(
        workspace="local",
        account=account.account,
        url=SERVER,
        directory=FOLDER,
        credential_env="AGL_OV_KEY",
        members={"lin": Member(user="lin", write=True)},
    )
    path.write_text(config.model_dump_json(), encoding="utf-8")
    local = "http://127.0.0.1:8767"
    app = create_app(path, origin=local, local=access)
    headers = {"Origin": SITE, "X-AGL-Request": "studio"}
    with TestClient(app, base_url=SITE, headers=headers) as browser:
        assert browser.get("/api/v1/profile").status_code == 403
        access.set_site(SITE, "", app.state.studio.sessions)
        assert LocalAccess(account, tmp_path).site == SITE
        assert browser.get("/api/v1/profile").status_code == 200
        assert browser.get("/api/v1/session").status_code == 401
        assert browser.post("/api/v1/shared/list", json={}).status_code == 401
        assert browser.post("/api/v1/shared/list", headers={"Origin": local}).status_code == 403
        for route in ("open", "invite", "publish", "revoke", "site", "readers", "cancel"):
            assert browser.post("/api/v1/local/" + route, json={}).status_code == 403
        assert browser.get("/api/v1/profile", headers={"Host": "other.example"}).status_code == 403
        token = access.invite("sam", SITE)
        access.set_site("", SITE, app.state.studio.sessions)
        with pytest.raises(Problem, match="credentials"):
            access.tickets.take(token, SITE)
        assert browser.get("/api/v1/profile").status_code == 403


def test_reader_opt_in_survives_restart_until_signed_out_or_revoked(tmp_path):
    devices = Devices(tmp_path, "owner")
    sessions = Sessions(devices=devices)
    owner = sessions.issue("owner", "owner-key", "")
    temporary = sessions.issue("guest", "temporary-key", "")
    reader = sessions.issue("sam", "reader-key", "", site=SITE, remember=True)
    another = sessions.issue("lin", "another-key", "", remember=True)
    saved = devices.path.read_text(encoding="utf-8")
    assert reader not in saved and another not in saved
    assert "owner-key" not in saved and "temporary-key" not in saved

    reopened = Sessions(devices=devices)
    for token in (owner, temporary, reader):
        with pytest.raises(Problem, match="credentials"):
            reopened.get(token)
    assert reopened.get(reader, SITE).user == "sam"
    assert reopened.get(another).user == "lin"
    reopened.revoke_user("sam")
    reopened.revoke(another)
    assert not json.loads(devices.path.read_text(encoding="utf-8"))
    with pytest.raises(Problem, match="credentials"):
        Sessions(devices=devices).get(reader, SITE)


def test_only_named_readers_can_be_remembered_and_access_expires(tmp_path, monkeypatch):
    devices = Devices(tmp_path, "owner")
    with pytest.raises(Problem, match="forbidden"):
        Sessions(devices=devices).issue("owner", "key", "", remember=True)
    with pytest.raises(Problem, match="forbidden"):
        Sessions().issue("sam", "key", "", remember=True)
    monkeypatch.setattr("agl.server.auth.time", lambda: 1000)
    reader = Sessions(devices=devices).issue("sam", "key", "", remember=True)
    monkeypatch.setattr("agl.server.auth.time", lambda: 1000 + 7 * 86400)
    with pytest.raises(Problem, match="credentials"):
        Sessions(devices=devices).get(reader)


def test_closing_the_remote_site_leaves_local_sessions_unchanged(tmp_path):
    devices = Devices(tmp_path, "owner")
    sessions = Sessions(devices=devices)
    local = sessions.issue("lin", "local-key", "", remember=True)
    remote = sessions.issue("sam", "remote-key", "", site=SITE, remember=True)
    short = sessions.issue("second", "short-key", "", site=SITE)
    sessions.revoke_site(SITE)
    assert sessions.get(local).user == "lin"
    for token in (remote, short):
        with pytest.raises(Problem, match="credentials"):
            sessions.get(token, SITE)
    assert Sessions(devices=devices).get(local).user == "lin"


def test_redeem_on_the_selected_site_only_and_cancel_pending_invitations():
    tickets = Tickets()
    local = tickets.issue("morgan")
    remote = tickets.issue("sam", SITE)
    with pytest.raises(Problem, match="credentials"):
        tickets.take(remote)
    assert tickets.take(remote, SITE) == "sam"
    again = tickets.issue("sam", SITE)
    assert tickets.names() == ["morgan", "sam"]
    tickets.revoke_site(SITE)
    with pytest.raises(Problem, match="credentials"):
        tickets.take(again, SITE)
    tickets.cancel("morgan")
    with pytest.raises(Problem, match="credentials"):
        tickets.take(local)
    assert not tickets.names()


@pytest.mark.parametrize(
    "url",
    [
        "http://studio.example.net",
        "https://user@host.net",
        "https://studio.net/room",
        "https://studio.net#fragment",
        "https://studio.net:0",
        "https://studio.net%2Fexample.net",
        "https://studio.net/?x=1",
        "https://studio.net\\@other.net",
    ],
)
def test_only_a_bare_https_origin_is_accepted(url):
    with pytest.raises(ValueError):
        reader_origin(url)
    assert reader_origin("https://Studio.example.net:443/") == "https://studio.example.net"
    assert reader_origin(SITE) == SITE
    assert not reader_origin("")
