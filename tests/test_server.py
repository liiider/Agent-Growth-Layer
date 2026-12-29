"""Public service contracts through the same SDK boundary as the CLI."""

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agl.cli import main
from agl.config import Problem
from agl.server.app import create_app

ORIGIN = "http://127.0.0.1:8765"
HEADERS = {"Origin": ORIGIN, "X-AGL-Request": "studio"}


@pytest.fixture
def workspace(lab, tmp_path, monkeypatch):
    path = tmp_path / "workspace.json"
    path.write_text(json.dumps(lab.config), encoding="utf-8")
    monkeypatch.setenv("AGL_ADMIN_USER", "alice-ov")
    monkeypatch.delenv("AGL_OV_KEY")
    return path


def browser(path, **options):
    return TestClient(create_app(path, origin=ORIGIN, **options), base_url=ORIGIN, headers=HEADERS)


def login(client, member="alice"):
    response = client.post("/api/v1/session", json={"api_key": f"test-{member}-ov"})
    assert response.status_code == 200, response.text
    assert "test-" not in response.text and "httponly" in response.headers["set-cookie"].lower()
    return response.json()["result"]


def test_status_shares_one_collector_per_request_and_isolates_errors(workspace, lab, monkeypatch):
    # No background workers should contribute requests to this count.
    monkeypatch.setattr("agl.server.service.Studio.start", lambda self: None)
    credentials = []
    original = lab.ov

    def track(request):
        if request.url.path == "/health":
            credentials.append(request.headers["X-API-Key"])
        return original(request)

    monkeypatch.setattr(lab, "ov", track)
    with browser(workspace) as client:
        login(client)
        credentials.clear()
        status = client.get("/api/v1/admin/status").json()["result"]
        assert set(status) == {"mem0", "ragflow"}
        assert credentials.count("test-collector") == 1
        assert all(row["mode"] == "active" for row in status.values())

        from agl.ledger import Ledger

        load = Ledger.load

        def broken(ledger):
            if ledger.alias == "mem0":
                raise Problem("conflict")
            return load(ledger)

        monkeypatch.setattr(Ledger, "load", broken)
        partial = client.get("/api/v1/admin/status").json()["result"]
        assert partial["mem0"]["error"] == "conflict"
        assert partial["ragflow"]["mode"] == "active"

        monkeypatch.delenv("COLLECTOR")
        errors = client.get("/api/v1/admin/status").json()["result"]
        assert set(errors) == set(status)
        assert all(row["error"] and not row["running"] for row in errors.values())
        assert "test-" not in json.dumps(errors)


def test_sessions_do_not_share_ambient_keys_or_grant_admin(workspace, lab):
    with browser(workspace) as client:
        assert client.get("/health").json()["healthy"]
        assert client.get("/api/v1/session").status_code == 401
        assert client.get("/api/v1/admin/workspace").status_code == 401
        response = client.post(
            "/api/v1/session",
            json={"api_key": "test-alice-ov"},
            headers={"Origin": "https://other.example"},
        )
        assert response.status_code == 403
        response = client.post("/api/v1/session", json={"api_key": "test-unknown"})
        assert response.status_code == 403 and "test-unknown" not in response.text
        member = login(client, "bob")
        assert not member["admin"] and member["member"] == "bob"
        assert client.get("/api/v1/admin/workspace").status_code == 403
        assert client.get("/api/v1/inbox").json()["result"]["items"] == []
        assert client.delete("/api/v1/session").status_code == 200
        assert client.get("/api/v1/session").status_code == 401
        assert login(client)["admin"]
        lab.authorized = False
        assert client.get("/api/v1/admin/workspace").status_code == 403


def policy(client):
    response = client.get("/api/v1/admin/workspace")
    assert response.status_code == 200 and "test-" not in response.text
    return response.json()["result"]


def test_bootstrap_opens_an_empty_workspace_without_storing_personal_keys(workspace, monkeypatch):
    monkeypatch.setenv("AGL_OV_URL", "http://127.0.0.1:1933")
    monkeypatch.setenv("AGL_ACCOUNT", "company")
    monkeypatch.setenv("AGL_WORKSPACE_NAME", "service")
    path = workspace.with_name("studio.json")
    with browser(path) as client:
        assert client.post("/api/v1/session", json={}).status_code == 400
        assert login(client)["member"] == "alice-ov"
        config = policy(client)
        assert config["name"] == "service" and config["members"] == {"alice-ov": "alice-ov"}
        assert client.get("/api/v1/inbox").json()["result"] == {"items": [], "partial": False}
    assert "test-alice-ov" not in path.read_text(encoding="utf-8")


def test_preview_template_needs_only_three_settings_for_first_login(workspace, monkeypatch):
    example = Path("deploy/studio.env.example").read_text(encoding="utf-8")
    keys = {line.split("=", 1)[0] for line in example.splitlines() if line and line[0] != "#"}
    assert keys == {"AGL_OV_URL", "AGL_ACCOUNT", "AGL_ADMIN_USER"}
    monkeypatch.setenv("AGL_OV_URL", "http://127.0.0.1:1933")
    monkeypatch.setenv("AGL_ACCOUNT", "company")
    path = workspace.with_name("fresh.json")
    with browser(path) as client:
        assert login(client)["admin"]
        config = policy(client)
        assert config["directory"] == "viking://resources/support" and not config["links"]
    monkeypatch.delenv("AGL_OV_URL")
    monkeypatch.delenv("AGL_ACCOUNT")
    with browser(path) as client:
        assert login(client)["admin"]


def test_shared_folder_only_uses_the_current_member_without_a_source(workspace, lab):
    workspace.write_text(json.dumps({k: v for k, v in lab.config.items() if k != "sync"}))
    lab.shared["other--manual--returns.agl.json"] = "hidden"
    listing = "/api/v1/shared/list"
    opening = "/api/v1/shared/open"
    with browser(workspace) as client:
        assert client.post(listing, json={}).status_code == 401
        login(client, "bob")
        group = client.post(listing, json={}).json()["result"]
        assert group["items"] == [{"path": "值班手册", "type": "folder"}]
        page = client.post(listing, json={"path": "值班手册"}).json()["result"]
        item = {"path": "值班手册/交接.md"}
        assert page["items"] == [{**item, "type": "file"}]
        assert not lab.shared_reads
        response = client.post(opening, json=item)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["result"]["content"] == lab.shared[item["path"]]
        assert lab.shared_reads == [("bob-ov", "viking://resources/support/值班手册/交接.md")]
        assert client.post(listing, json={"scope": "sessions"}).status_code == 400
        assert client.post(listing, json={"offset": -1}).status_code == 400
        for path in ("../escape", "/root", "viking://user/bob-ov/memories", "a/%2e%2e/b"):
            assert client.post(opening, json={"path": path}).status_code == 400
        other = {"path": "other--manual--returns.agl.json"}
        assert client.post(opening, json=other).status_code == 403
        lab.authorized = False
        assert client.post(opening, json=item).status_code == 403
        assert client.post(listing, json={}).status_code == 403
        assert len(lab.shared_reads) == 1
        assert not lab.calls


def test_shared_directory_pages_do_not_prefetch_text(workspace, lab):
    workspace.write_text(json.dumps({k: v for k, v in lab.config.items() if k != "sync"}))
    lab.shared = {f"file-{index:03}.txt": "Text" for index in range(101)}
    with browser(workspace) as client:
        login(client)
        first = client.post("/api/v1/shared/list", json={}).json()["result"]
        assert first["next_offset"] == 100 and len(first["items"]) == 100
        page = client.post("/api/v1/shared/list", json={"offset": 100}).json()["result"]
        assert page["next_offset"] is None and len(page["items"]) == 1
        assert not lab.shared_reads


def test_setup_reports_variable_names_without_values(workspace, monkeypatch, capsys):
    from agl.server import app

    monkeypatch.setattr(app, "STATIC", workspace.parent)
    (workspace.parent / "index.html").touch()
    monkeypatch.setenv("AGL_OV_URL", "https://user:private-value@example.org")
    monkeypatch.setenv("AGL_ACCOUNT", "company")
    path = workspace.with_name("new.json")
    args = ["--config", str(path), "serve"]
    assert main(args) == 1
    error = capsys.readouterr().err
    assert "AGL_OV_URL" in error and "private-value" not in error and not path.exists()
    monkeypatch.setenv("AGL_OV_URL", "https://example.org")
    monkeypatch.setenv("AGL_LINK_HANDBOOK", "ragflow https://ragflow.example.org")
    assert main(args) == 1
    assert "AGL_HANDBOOK_SYNC" in capsys.readouterr().err
    assert not path.exists()


def test_reusing_a_connection_for_another_host_cannot_forward_its_keys(workspace, lab, monkeypatch):
    monkeypatch.setenv("AGL_LINK_DEMO", "ragflow https://other.example.org")
    monkeypatch.setenv("AGL_DEMO_SYNC", "test-ragflow-sync")
    lab.sources["ragflow"]["credential_env"] = "AGL_DEMO_SYNC"
    workspace.write_text(json.dumps(lab.config), encoding="utf-8")
    with pytest.raises(Problem, match="invalid"):
        create_app(workspace, origin=ORIGIN)
    assert not lab.calls


def until_synced(client, name):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        status = client.get("/api/v1/admin/status").json()["result"][name]
        if status["last_success"] and not status["running"]:
            return status
        time.sleep(0.1)
    pytest.fail("No confirmed sync")


def test_dataset_picker_only_uses_the_pinned_admin_reader(workspace, lab, monkeypatch):
    path = "/api/v1/admin/links/manual/datasets"
    workspace.write_text(json.dumps({k: v for k, v in lab.config.items() if k != "sync"}))
    monkeypatch.setenv("AGL_LINK_MANUAL", "ragflow https://ragflow.example.org")
    monkeypatch.setenv("AGL_MANUAL_SYNC", "test-ragflow-sync")
    monkeypatch.setenv("AGL_MANUAL_READ_SELF", "test-ragflow-self")
    with browser(workspace) as client:
        login(client)
        assert not policy(client)["collector_ready"]
        assert client.get(path).status_code == 403
        assert not lab.calls

    monkeypatch.setenv("AGL_MANUAL_ADMIN_READER", "AGL_MANUAL_READ_SELF")
    monkeypatch.setenv("AGL_COLLECTOR_KEY", "test-collector")
    with browser(workspace) as client:
        assert client.get(path).status_code == 401
        login(client, "bob")
        assert client.get(path).status_code == 403
        login(client)
        assert policy(client)["collector_ready"]
        assert client.get(path + "?page=0").status_code == 400
        assert not lab.calls
        response = client.get(path)
        assert response.json()["result"] == {
            "items": [{"id": "policies", "name": "退换货政策"}],
            "more": False,
        }
        assert len(lab.calls) == 1
        assert lab.calls[0][-1] == "test-ragflow-self"
        payload = {
            "revision": policy(client)["revision"],
            "name": "manual",
            "link": "manual",
            "scope": "policies",
            "retention": "reference",
            "agents": [],
            "readers": {"bob": "AGL_MANUAL_READ_SELF"},
        }
        assert client.post("/api/v1/admin/sources", json=payload).status_code == 403
        lab.read_denied.add("test-ragflow-self")
        response = client.get(path)
        assert response.status_code == 403 and "restricted" not in response.text
        assert client.get("/api/v1/session").status_code == 200
        assert not policy(client)["sources"]


def test_dataset_picker_rejects_unbound_and_shared_keys(workspace, monkeypatch):
    from agl.server.config import SetupError

    monkeypatch.setenv("AGL_LINK_MANUAL", "ragflow https://ragflow.example.org")
    monkeypatch.setenv("AGL_MANUAL_SYNC", "test-ragflow-sync")
    monkeypatch.setenv("AGL_MANUAL_READ_A", "test-ragflow-sync")
    for ref in ("AGL_COLLECTOR_KEY", "AGL_MANUAL_READ_A"):
        monkeypatch.setenv("AGL_MANUAL_ADMIN_READER", ref)
        with pytest.raises(SetupError, match="AGL_MANUAL_ADMIN_READER"):
            create_app(workspace, origin=ORIGIN)
    monkeypatch.setenv("AGL_MANUAL_READ_A", "test-ragflow-owner")
    monkeypatch.setenv("AGL_MANUAL_READ_TEAM", "test-ragflow-owner")
    with pytest.raises(SetupError, match="AGL_MANUAL_READ_TEAM"):
        create_app(workspace, origin=ORIGIN)


def test_restart_rejects_reserved_admin_reader_assigned_to_someone_else(
    workspace, lab, monkeypatch
):
    monkeypatch.setenv("AGL_LINK_MANUAL", "ragflow https://ragflow.example.org")
    monkeypatch.setenv("AGL_MANUAL_SYNC", "test-ragflow-sync")
    monkeypatch.setenv("AGL_MANUAL_READ_SELF", "test-ragflow-self")
    monkeypatch.setenv("AGL_MANUAL_ADMIN_READER", "AGL_MANUAL_READ_SELF")
    lab.sources["ragflow"]["readers"] = {"bob": "AGL_MANUAL_READ_SELF"}
    workspace.write_text(json.dumps(lab.config), encoding="utf-8")
    with pytest.raises(Problem, match="invalid"):
        create_app(workspace, origin=ORIGIN)
    assert not lab.calls


def test_first_source_shared_views_controls_and_restart(workspace, lab, monkeypatch):
    monkeypatch.setenv("AGL_LINK_MANUAL", "ragflow https://ragflow.example.org")
    monkeypatch.setenv("AGL_MANUAL_SYNC", "test-ragflow-sync")
    monkeypatch.setenv("AGL_MANUAL_READ_SALES", "test-ragflow-sales")
    monkeypatch.setenv("AGL_COLLECTOR", "collector")
    monkeypatch.setenv("AGL_COLLECTOR_KEY", "test-collector")
    data = {k: v for k, v in lab.config.items() if k != "sync"}
    workspace.write_text(json.dumps(data), encoding="utf-8")
    with browser(workspace) as client:
        login(client)
        current = policy(client)
        assert not current["sources"] and current["links"][0]["name"] == "manual"
        source = {
            "revision": current["revision"],
            "name": "handbook",
            "link": "manual",
            "scope": "policies",
            "retention": "sealed",
            "readers": {"bob": "AGL_MANUAL_READ_SALES"},
            "agents": ["support", "sales"],
        }
        path = "/api/v1/admin/sources"
        for extra in (
            {"url": "https://other.example"},
            {"readers": {"bob": "AGL_COLLECTOR_KEY"}},
            {"agents": ["sales", "sales"]},
        ):
            assert client.post(path, json={**source, **extra}).status_code == 400
        assert not lab.calls
        assert client.post(path, json=source).status_code == 200
        assert client.post(path, json=source).status_code == 409
        assert until_synced(client, "handbook")["available"] == 2
        assert client.get("/api/v1/inbox").json()["result"]["items"] == []
        login(client, "bob")
        items = client.get("/api/v1/inbox?agent=sales").json()["result"]["items"]
        assert len(items) == 2
        query = {"agent": "sales", "source": "handbook", "key": items[0]["key"]}
        detail = client.get("/api/v1/record", params=query).json()["result"]
        assert detail["content"]["text"] == "七天" and detail["version"] == 1
        assert client.post(path + "/handbook/pause").status_code == 403
        login(client)
        change = {
            "revision": policy(client)["revision"],
            "agents": ["support"],
            "readers": source["readers"],
        }
        assert client.put(path + "/handbook", json=change).status_code == 200
        login(client, "bob")
        assert client.get("/api/v1/record", params=query).status_code == 404
        login(client)
        for action in ("pause", "resume", "disable"):
            assert client.post(f"{path}/handbook/{action}").status_code == 200
    lab.calls.clear()
    assert "test-" not in workspace.read_text(encoding="utf-8")
    with browser(workspace) as client:
        login(client)
        assert policy(client)["sources"]["handbook"]["agents"] == ["support"]
        status = client.get("/api/v1/admin/status").json()["result"]["handbook"]
        assert status["mode"] == "disabled" and status["stored"] == 2
        login(client, "bob")
        assert client.get("/api/v1/inbox").json()["result"]["items"] == []
        assert not lab.calls


def test_member_removal_revokes_sessions_and_reader_grants(workspace, lab):
    with browser(workspace) as client:
        login(client, "bob")
        token = client.cookies["agl_session"]
        client.cookies.clear()
        login(client)
        path = "/api/v1/admin/members"
        revision = policy(client)["revision"]
        body = {"revision": revision, "name": "buyer", "user": "buyer-ov"}
        assert client.post(path, json=body).status_code == 200
        revision = policy(client)["revision"]
        for name, code in (("alice", 403), ("bob", 200)):
            response = client.delete(f"{path}/{name}", params={"revision": revision})
            assert response.status_code == code
        assert "bob" not in policy(client)["members"]
        client.cookies.clear()
        client.cookies.set("agl_session", token)
        assert client.get("/api/v1/session").status_code == 401
