"""End-to-end CLI requests through the actual SDK and four simulated HTTP APIs."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from agl.cli import main

PRIVATE = "viking://user/collector/resources"
DATASET = "/api/v1/datasets/policies/documents"


def ok(data):
    return httpx.Response(200, json=data)


class Lab:
    def __init__(self):
        self.files = {}
        self.folders = set()
        self.shared = {"值班手册/交接.md": "到店自提请带取件码。"}
        self.shared_reads = []
        self.lose_receipt = False
        self.calls = []
        self.doc_writes = 0
        self.docs = [("same", 1000, "七天".encode()), ("next", 2000, b"\xff\xfe")]
        self.memory = {
            "id": "same",
            "memory": "邮件",
            "user_id": "customer",
            "updated_at": "2026-01-01T00:00:00Z",
        }
        self.read_denied = set()
        self.fail_page = None
        self.fail_write = False
        self.authorized = True
        self.activity = None

    def ov(self, request):
        user = request.headers["X-API-Key"].removeprefix("test-")
        url = request.url
        uri = url.params.get("uri", "")
        if url.path == "/health":
            return ok(
                {
                    "status": "ok",
                    "healthy": True,
                    "account_id": "company",
                    "auth_mode": "api_key",
                    "user_id": user,
                    "version": "0.6.0",
                    "role": "user",
                }
            )
        if url.path == "/api/v1/acl":
            result = {"uri": uri}
        elif url.path == "/api/v1/fs/mkdir":
            folder = json.loads(request.content)["uri"]
            assert user == "collector" and folder.startswith(PRIVATE + "/agl-")
            self.folders.add(folder)
            result = {"uri": folder}
        elif url.path == "/api/v1/fs/stat":
            if uri.startswith(PRIVATE) and uri not in self.folders:
                return httpx.Response(404, json={"status": "error", "error": {"code": "NOT_FOUND"}})
            result = {"uri": uri, "isDir": True, "access": "read" if self.authorized else "denied"}
        elif url.path == "/api/v1/fs/ls":
            assert user in {"alice-ov", "bob-ov"} and uri.startswith("viking://resources/support")
            names = {
                ("viking://resources/support/" + name).removeprefix(uri + "/").split("/")[0]
                for name in self.shared
                if ("viking://resources/support/" + name).startswith(uri + "/")
            }
            result = [
                {
                    "uri": uri + "/" + name,
                    "access": "read",
                    "isDir": (uri + "/" + name).removeprefix("viking://resources/support/")
                    not in self.shared,
                }
                for name in sorted(names)
            ]
            result.append({"uri": uri + "/restricted.md", "access": "denied", "isDir": False})
            offset = int(url.params["offset"])
            end = offset + int(url.params["limit"])
            return ok({"status": "ok", "result": result[offset:end], "has_more": len(result) > end})
        elif url.path == "/api/v1/content/read" and uri.startswith("viking://resources/support/"):
            assert user in {"alice-ov", "bob-ov"}
            self.shared_reads.append((user, uri))
            path = uri.removeprefix("viking://resources/support/")
            if path not in self.shared:
                return httpx.Response(403, json={"status": "error"})
            result = self.shared[path]
        elif url.path == "/api/v1/content/read":
            assert user == "collector" and uri.startswith(PRIVATE + "/")
            if uri not in self.files:
                return httpx.Response(404, json={"status": "error", "error": {"code": "NOT_FOUND"}})
            result = self.files[uri]
        elif url.path == "/api/v1/content/batch-write":
            body = json.loads(request.content)
            assert user == "collector" and body["root_uri"] in self.folders
            assert body["defer_processing"] and not body.get("skip_conflicts")
            result = {"root_uri": body["root_uri"], "updated": [], "created": [], "unchanged": []}
            for op in body["operations"]:
                path = op["uri"]
                assert path.startswith(PRIVATE + "/")
                old = self.files.get(path)
                if path.endswith((".state.json", "/mode.txt")):
                    if old is None:
                        assert op["if_absent"]
                    else:
                        assert op["expected_sha256"] == hashlib.sha256(old.encode()).hexdigest()
                else:
                    self.doc_writes += 1
                    if self.fail_write:
                        return httpx.Response(503, text="restricted")
                self.files[path] = op["content"]
                if path.endswith(".record.json") and self.lose_receipt:
                    return ok({"status": "ok", "result": result})
                action = "created" if old is None else "updated"
                result["unchanged" if old == op["content"] else action].append(path)
        else:
            pytest.fail(f"Unexpected OV request {url.path}")
        return ok({"status": "ok", "result": result})

    def respond(self, request):
        url = request.url
        if url.host == "127.0.0.1":
            return self.ov(request)
        assert request.method == "GET"
        token = request.headers.get("X-API-Key") or request.headers["Authorization"].split()[1]
        assert token.startswith("test-") and token.split("-")[1] == url.host.split(".")[0]
        self.calls.append((url.host, url.path, dict(url.params), token))
        if token in self.read_denied:
            if url.path == DATASET:
                return ok({"code": 403, "message": "restricted", "data": None})
            return httpx.Response(403, text="restricted")
        if self.activity and url.host.startswith(("dify.", "langfuse.")):
            return self.activity(request)
        if url.path == "/memories":
            assert url.params["user_id"] == "customer" and url.params["top_k"] == "1000"
            if isinstance(self.memory, list):
                return ok({"results": self.memory})
            return ok({"results": [self.memory] if self.memory else []})
        if url.path == "/memories/same/history":
            return ok([{"new_memory": "短信"}, {"old_memory": "短信", "new_memory": "邮件"}])
        if url.path == "/api/v1/datasets":
            datasets = [{"id": "policies", "name": "退换货政策", "owner": "not for the client"}]
            return ok({"code": 0, "data": datasets, "total": 1})
        if url.path == DATASET:
            i = int(url.params["page"]) - 1
            if self.fail_page == i + 1:
                return httpx.Response(429, text="restricted")
            docs = self.docs
            if "id" in url.params:
                docs = [doc for doc in docs if doc[0] == url.params["id"]]
            rows = [
                {"id": key, "dataset_id": "policies", "update_time": stamp, "name": "政策"}
                for key, stamp, _ in docs[i : i + 1]
            ]
            return ok({"code": 0, "data": {"total": len(docs), "docs": rows}})
        if url.path.startswith(DATASET + "/"):
            data = next(body for key, _, body in self.docs if url.path == DATASET + "/" + key)
            return httpx.Response(
                200,
                content=data,
                headers={
                    "Content-Type": "application/octet-stream",
                    "Content-Disposition": 'attachment; filename="refund.pdf"',
                },
            )
        pytest.fail(f"Unexpected source request {url.path}")


@pytest.fixture
def lab(monkeypatch, tmp_path, capsys):
    remote = Lab()
    config = json.loads(Path("workspace.example.json").read_bytes())
    config["sync"] = {
        "collector": "collector",
        "credential_env": "COLLECTOR",
        "sources": {
            kind: {
                "kind": kind,
                "url": f"https://{kind}.example.org",
                "scope": scope,
                "credential_env": f"{kind.upper()}_SYNC",
                "retention": "sealed",
                "readers": {"alice": f"{kind.upper()}_READ"},
                "agent": "support",
            }
            for kind, scope in [("mem0", "customer"), ("ragflow", "policies")]
        },
    }
    remote.config = config
    remote.sources = config["sync"]["sources"]
    monkeypatch.setenv("AGL_OV_KEY", "test-alice-ov")
    monkeypatch.setenv("COLLECTOR", "test-collector")
    for kind in ("mem0", "ragflow", "dify", "langfuse"):
        for role in ("sync", "read"):
            monkeypatch.setenv(f"{kind}_{role}".upper(), f"test-{kind}-{role}")

    async def respond(self, request):
        return remote.respond(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _, req: remote.respond(req))

    def run(*args, code=0):
        path = tmp_path / "policy.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        status = main(["--config", str(path), *args])
        output = capsys.readouterr()
        raw = output.out + output.err
        assert "test-" not in raw and "restricted" not in raw
        if code or args[0] == "sync":
            for private in ("七天", "邮件", "短信", "政策", "same", "customer"):
                assert private not in raw
        assert status == code, raw
        return json.loads(raw)

    remote.run = run
    return remote
