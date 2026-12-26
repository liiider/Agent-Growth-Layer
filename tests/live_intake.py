"""Opt-in, loopback-only intake against an installed wheel and a disposable account.

A small HTTP fixture supplies a RAGFlow document. Optionally set AGL_TEST_MEM_PORT
and AGL_TEST_MEM_SYNC/READ for a separate Mem0 OSS lab instance with a single
visible memory under user 'customer' and at least two history events.
"""

import json
import os
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from live_openviking import prepare
from openviking_sdk import SyncHTTPClient
from openviking_sdk.errors import NotFoundError, PermissionDeniedError

from agl.config import Workspace
from agl.connection import connect
from agl.intake import watch
from agl.ledger import Ledger


class Document(BaseHTTPRequestHandler):
    version = 1
    requests = 0
    allowed = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        cls = type(self)
        cls.requests += 1
        key = self.headers["Authorization"]
        sync = "Bearer " + os.environ["AGL_RAGFLOW_SYNC"]
        read = "Bearer " + os.environ["AGL_RAGFLOW_ALICE"]
        if key != sync and (not cls.allowed or key != read):
            return self.send_error(403)
        root = "/api/v1/datasets/returns-dataset/documents"
        version = cls.version
        if self.path.startswith(root + "?"):
            doc = {"id": "policy", "update_time": version * 1000, "dataset_id": "returns-dataset"}
            body = json.dumps({"code": 0, "data": {"total": 1, "docs": [doc]}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        elif self.path == root + "/policy":
            body = f"Return within {7 * version} days".encode()
            self.send_response(200)
            self.send_header("Content-Disposition", "attachment")
        else:
            return self.send_error(404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if key == sync and version == 1 and self.path == root + "/policy":
            cls.version = 2


def smoke(server: ThreadingHTTPServer, *, change_preference=None) -> None:
    config, path, admin, alice, bob = prepare()
    del os.environ["AGL_TEST_ROOT"]
    account = config["account"]
    sync = json.loads(Path("workspace.sync.example.json").read_bytes())["sync"]
    feeds = sync["sources"]
    feeds["handbook"]["url"] = f"http://127.0.0.1:{server.server_port}"
    sync["interval_seconds"] = 1
    sync["sources"] = {"handbook": feeds["handbook"]}
    use_mem0 = "AGL_TEST_MEM_PORT" in os.environ
    if use_mem0:
        sync["sources"]["preferences"] = {
            **feeds["preferences"],
            "scope": "customer",
            "url": f"http://127.0.0.1:{int(os.environ['AGL_TEST_MEM_PORT'])}",
        }
        os.environ["AGL_MEM0_SYNC"] = os.environ["AGL_TEST_MEM_SYNC"]
        os.environ["AGL_MEM0_ALICE"] = os.environ["AGL_TEST_MEM_READ"]
    os.environ["AGL_RAGFLOW_SYNC"] = secrets.token_hex(24)
    os.environ["AGL_RAGFLOW_ALICE"] = secrets.token_hex(24)
    collector = admin.admin_register_user(account, sync["collector"])["user_key"]
    os.environ[sync["credential_env"]] = collector
    config["sync"] = sync
    path.write_text(json.dumps(config), encoding="utf-8")
    workspace = Workspace.model_validate(config)

    def cli(*args, member=alice, error=None):
        env = {**os.environ, config["credential_env"]: member, "PYTHONUTF8": "1"}
        run = subprocess.run(
            [sys.executable, "-m", "agl.cli", "--config", str(path), *args],
            env=env,
            capture_output=True,
            timeout=60,
        )
        output = (run.stdout + run.stderr).decode()
        assert all(
            token not in output for token in (collector, alice, bob, env["AGL_RAGFLOW_SYNC"])
        )
        parsed = json.loads(output)
        if error:
            assert run.returncode and parsed["error"] == error, parsed
        else:
            assert not run.returncode, parsed
        return parsed

    # The fixture changes immediately after the first response. The same
    # foreground worker must receive V2 without any second invocation.
    stop = threading.Event()
    deliveries = dict.fromkeys(sync["sources"], 0)

    def received(name, status):
        assert not status["error"] and status["last_success"], status
        deliveries[name] += 1
        if name == "preferences" and deliveries[name] == 1 and change_preference:
            change_preference()
        if all(count >= 2 for count in deliveries.values()):
            stop.set()

    watch(workspace, list(sync["sources"]), shutdown=stop, publish=received)

    items = cli("inbox", "--agent", "support")["items"]
    current = cli("show", "handbook", "document:policy")
    assert current["version"] == 2 and current["content"]["text"] == "Return within 14 days"
    assert len(items) == (2 if use_mem0 else 1)
    if use_mem0:
        key = next(row["key"] for row in items if row["source"] == "preferences")
        copy = cli("show", "preferences", key)
        assert len(copy["content"]["history"]) >= 2
        if change_preference:
            assert copy["version"] == 2 and len(copy["content"]["history"]) >= 3
            print("A source-side correction was received by the same worker", flush=True)
        print("Mem0 REST memory, ownership and revision history read back", flush=True)
    assert cli("inbox", member=bob)["items"] == []
    print("Watcher received revisions 1 and 2. Unmapped member saw nothing.", flush=True)

    owner = SyncHTTPClient(url=config["url"], api_key=collector)
    owner.initialize()
    with connect(workspace, collector=True) as service:
        folder = Ledger(service, "handbook").folder
    objects = owner.ls_page(folder, limit=100, include_abstract=False)["result"]
    uri = next(row["uri"] for row in objects if row["uri"].endswith(".record.json"))
    owner.close()
    reader = SyncHTTPClient(url=config["url"], api_key=alice)
    reader.initialize()
    try:
        reader.read_raw(uri)
    except (NotFoundError, PermissionDeniedError):
        print("Private copy inaccessible through direct member SDK read", flush=True)
    else:
        raise AssertionError("Member could bypass the live source check")
    finally:
        reader.close()
    Document.allowed = False
    cli("show", "handbook", "document:policy", error="not_visible")
    Document.allowed = True
    cli("sync", "disable", "handbook")
    previous = Document.requests
    report = cli("sync", "once")["sources"]
    assert report["handbook"]["mode"] == "disabled"
    if use_mem0:
        assert report["preferences"]["available"] == 1
    cli("show", "handbook", "document:policy", error="not_visible")
    assert Document.requests == previous
    admin.acl_revoke(config["directory"], "user:alice-ov")
    cli("inbox", error="forbidden")
    admin.close()
    print("Revoked at source and workspace. No requests after disable.", flush=True)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Document) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            smoke(server)
        finally:
            server.shutdown()
