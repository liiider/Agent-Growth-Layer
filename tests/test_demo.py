"""The sample is a separate static site, even on hosts with a live workspace."""

from fastapi.testclient import TestClient

from agl.cli import main


def test_demo_has_no_session_admin_or_workspace(tmp_path, monkeypatch):
    from agl.server import demo

    page = tmp_path / "demo.html"
    page.write_text("<h1>示例工作区</h1>", encoding="utf-8")
    monkeypatch.setattr(demo, "PAGE", page)
    monkeypatch.setenv("AGL_WORKSPACE", "invalid-path")
    monkeypatch.setenv("AGL_LINK_TEST", "invalid-connection")
    with TestClient(demo.create_app()) as client:
        assert client.get("/health").json() == {"healthy": True}
        response = client.get("/")
        assert response.text == "<h1>示例工作区</h1>"
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        for path in ("session", "inbox", "admin/workspace", "admin/sources"):
            assert client.get("/api/v1/" + path).status_code == 404
            assert client.post("/api/v1/" + path).status_code == 404


def test_demo_command_starts_without_configuration(tmp_path, monkeypatch):
    import uvicorn

    from agl.server import demo

    page = tmp_path / "demo.html"
    page.touch()
    monkeypatch.setattr(demo, "PAGE", page)
    monkeypatch.delenv("AGL_WORKSPACE", raising=False)
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))
    assert main(["demo"]) == 0
    assert calls[0]["host"] == "127.0.0.1" and calls[0]["port"] == 8765
    assert main(["demo", "--port", "0"]) == 1
