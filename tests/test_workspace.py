"""Run the CLI through the published SDK. Only the remote HTTP service is simulated."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from agl.cli import main
from agl.records import guarded_write

ROOT = "viking://resources/support"
TARGET = ROOT + "/support--kb--refund.agl.json"
HOME = "viking://user/alice-ov"
SOURCE = "https://kb.example.org/rules/27"


def test_guarded_write_distinguishes_an_empty_file_from_a_missing_file():
    assert guarded_write(TARGET, "new", None) == {
        "uri": TARGET,
        "content": "new",
        "if_absent": True,
    }
    assert guarded_write(TARGET, "new", "") == {
        "uri": TARGET,
        "content": "new",
        "expected_sha256": hashlib.sha256(b"").hexdigest(),
    }


class Service:
    def __init__(self):
        self.user = "alice-ov"
        self.account = "company"
        self.role = "user"
        self.acl = {"user:alice-ov": "manage", "user:bob-ov": "read"}
        self.files = {ROOT + "/manual.md": "手册", HOME + "/memories/pref.md": "偏好"}
        self.writes = []
        self.blocked = set()
        self.calls = []
        self.status = 200

    def request(self, request):
        path = request.url.path
        uri = request.url.params.get("uri", "")
        self.calls.append((path, uri))
        assert request.headers["X-API-Key"] == "local-test-value"
        if self.status != 200 or uri in self.blocked:
            return httpx.Response(self.status if self.status != 200 else 403, text="sensitive")
        if path == "/health":
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "healthy": True,
                    "version": "0.6.0",
                    "auth_mode": "api_key",
                    "account_id": self.account,
                    "user_id": self.user,
                    "role": self.role,
                },
            )
        if path == "/api/v1/acl":
            result = {
                "uri": uri,
                "acl_mode": "restricted",
                "effective_entries": [
                    {"principal": who, "level": level} for who, level in self.acl.items()
                ],
            }
        elif path == "/api/v1/fs/stat":
            result = {"uri": uri, "access": "manage", "isDir": True}
        elif path == "/api/v1/fs/ls":
            result = [
                {"uri": key, "isDir": False, "access": "read"}
                for key in self.files
                if key.startswith(uri + "/")
            ]
            result.append({"uri": uri + "/sensitive", "access": "denied", "isDir": False})
        elif path == "/api/v1/sessions":
            result = [{"session_id": "s1", "uri": HOME + "/sessions/s1"}]
        elif path == "/api/v1/sessions/s1/context":
            result = {"messages": [{"role": "user", "parts": [{"text": "对话"}]}]}
        elif path == "/api/v1/content/read":
            if uri not in self.files:
                return httpx.Response(
                    404,
                    json={
                        "status": "error",
                        "error": {"code": "NOT_FOUND", "message": "sensitive"},
                    },
                )
            result = self.files[uri]
        elif path == "/api/v1/content/batch-write":
            body = json.loads(request.content)
            self.writes.append(body)
            assert body["root_uri"] == ROOT and body["defer_processing"] and body["use_snapshot"]
            (item,) = body["operations"]
            assert item["uri"] == TARGET
            if TARGET in self.files:
                assert (
                    item["expected_sha256"]
                    == hashlib.sha256(self.files[TARGET].encode()).hexdigest()
                )
                action = "updated"
            else:
                assert item["if_absent"] is True
                action = "created"
            self.files[TARGET] = item["content"]
            result = {"root_uri": ROOT, action: [TARGET]}
        else:
            pytest.fail(f"Unexpected request {path}")
        return httpx.Response(200, json={"status": "ok", "result": result})


@pytest.fixture
def service(monkeypatch):
    remote = Service()
    monkeypatch.setenv("AGL_OV_KEY", "local-test-value")

    async def respond(self, request):
        return remote.request(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _, req: remote.request(req))
    return remote


@pytest.fixture
def run(capsys):
    def invoke(*args, error=None):
        code = main(["--config", "workspace.example.json", *args])
        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert "sensitive" not in output and "local-test-value" not in output
        result = json.loads(output)
        if error:
            assert code != 0 and result["error"] == error
            assert "refund" not in output and "手册" not in output
        else:
            assert code == 0, result
        return result

    return invoke


def test_browse(service, run):
    report = run("doctor")
    assert report["member"] == "alice" and report["server"] == "0.6.0"
    assert report["scopes"]["resources"] == "empty"
    for kind, name, text in [
        ("shared", "manual.md", "手册"),
        ("memories", "pref.md", "偏好"),
        ("sessions", "s1", "对话"),
    ]:
        assert name in str(run("list", kind))
        assert text in str(run("open", kind, name))


def test_managed_copy(service, run, tmp_path):
    path = tmp_path / "policy.txt"
    path.write_bytes("七天\r\n".encode())
    args = ("save", "kb", "refund", "--original", SOURCE, "--file", str(path), "--version")
    assert run(*args, "1")["uri"] == TARGET
    assert run("open", "shared", TARGET.split("/")[-1])["content"] == "七天\r\n"
    assert run(*args, "1")["status"] == "unchanged"
    path.write_text("十四天", encoding="utf8")
    run(*args, "1", error="conflict")
    run(*args, "2")
    run(*args, "1", error="conflict")
    record = run("open", "shared", TARGET.split("/")[-1])
    assert record["content"] == "十四天"
    assert [change["version"] for change in record["history"]] == [1, 2]
    assert record["original"] == SOURCE and record["version"] == 2
    assert len(service.writes) == 2
    service.blocked.add(TARGET)
    run("open", "shared", TARGET.split("/")[-1], error="forbidden")


def test_reference_and_acl(service, run):
    args = ("save", "kb", "refund", "--version", "1", "--original", SOURCE, "--reference-only")
    service.user = "bob-ov"
    run(*args, error="forbidden")
    service.user = "alice-ov"
    service.acl["user:*"] = "read"
    run(*args, error="forbidden")
    assert not service.writes
    service.acl.pop("user:*")
    run(*args)
    record = run("open", "shared", TARGET.split("/")[-1])
    assert record["content"] is None and record["original"] == SOURCE


@pytest.mark.parametrize(
    ("field", "value"),
    [("account", "other"), ("user", "outsider"), ("role", "root"), ("role", "admin")],
)
def test_identity(service, run, field, value):
    setattr(service, field, value)
    run("list", "memories", error="forbidden")
    assert service.calls == [("/health", "")]


@pytest.mark.parametrize(
    ("status", "error"), [(401, "credentials"), (403, "forbidden"), (503, "unavailable")]
)
def test_diagnostics(service, run, status, error):
    service.status = status
    run("doctor", error=error)


@pytest.mark.parametrize("path", ["../other", r"a\b", "%2e%2e/a", "/x", "viking://resources/x"])
def test_paths(service, run, path):
    run("open", "shared", path, error="invalid")
    assert all(not endpoint.endswith("/read") for endpoint, _ in service.calls)


def test_missing_key_and_untrusted_endpoint(service, run, monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("AGL_OV_KEY")
    run("doctor", error="credentials")
    config = json.loads(Path("workspace.example.json").read_text())
    config["url"] = "http://remote.example"
    path = tmp_path / "workspace.json"
    path.write_text(json.dumps(config))
    assert main(["--config", str(path), "doctor"]) != 0
    assert "invalid" in capsys.readouterr().err
    assert not service.calls


def test_workspace_policy(service, monkeypatch, tmp_path, capsys):
    config = json.loads(Path("workspace.example.json").read_text())
    config["workspace"] = "billing"
    config["members"]["alice"]["private"] = False
    config["members"]["alice"]["write"] = False
    path = tmp_path / "workspace.json"
    path.write_text(json.dumps(config))
    monkeypatch.setenv("AGL_WORKSPACE", str(path))
    service.files[TARGET] = "sensitive"
    assert main(["doctor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["write"] == report["scopes"]["sessions"] == "disabled"
    assert main(["list", "shared"]) == 0
    assert "refund" not in capsys.readouterr().out
    for args in (["open", "shared", TARGET.split("/")[-1]], ["list", "memories"]):
        assert main(args) == 1
        assert json.loads(capsys.readouterr().err)["error"] == "forbidden"
    assert not any(uri.startswith(HOME) or uri == TARGET for _, uri in service.calls)


def test_no_implicit_credentials_to_current_directory(service, monkeypatch, tmp_path, capsys):
    (tmp_path / "workspace.json").write_bytes(Path("workspace.example.json").read_bytes())
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGL_WORKSPACE", raising=False)
    assert main(["doctor"]) == 1
    assert "invalid" in capsys.readouterr().err
    assert not service.calls


def test_failed_acl_hides_metadata_and_malformed_listing_is_not_empty(service, run, monkeypatch):
    service.blocked.add("viking://resources")
    run("list", "shared", error="forbidden")
    assert not any(path.endswith("/ls") for path, _ in service.calls)
    request = service.request

    def malformed(req):
        if req.url.path.endswith("/ls"):
            return httpx.Response(200, text="<html>sensitive</html>")
        return request(req)

    monkeypatch.setattr(service, "request", malformed)
    run("list", "memories", error="unavailable")


def test_server_version_conflict(service, run, monkeypatch):
    request = service.request

    def stale(req):
        if req.url.path.endswith("/batch-write"):
            return httpx.Response(409, text="sensitive")
        return request(req)

    monkeypatch.setattr(service, "request", stale)
    run(
        "save",
        "kb",
        "refund",
        "--version",
        "1",
        "--original",
        SOURCE,
        "--reference-only",
        error="conflict",
    )
    assert not service.writes
