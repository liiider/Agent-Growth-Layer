"""Opt-in smoke test for a disposable loopback server, never a shared installation.

Creates one fresh account. The server needs a working directory embedding provider.
Run with the installed wheel in the current Python environment.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
from openviking_sdk import SyncHTTPClient


def prepare() -> tuple[dict, Path, SyncHTTPClient, str, str]:
    url = f"http://127.0.0.1:{int(os.environ['AGL_TEST_PORT'])}"
    key = os.environ["AGL_TEST_ROOT"]
    config = json.loads(Path("workspace.example.json").read_text(encoding="utf-8"))
    account = "agl" + uuid4().hex[:12]
    config.update(url=url, account=account)
    work = Path("data", account)
    work.mkdir(parents=True)
    workspace = work / "workspace.json"
    workspace.write_text(json.dumps(config), encoding="utf-8")
    root = config["directory"]

    response = httpx.post(
        url + "/api/v1/admin/accounts",
        headers={"X-API-Key": key},
        json={
            "account_id": account,
            "admin_user_id": "manager",
            "settings": {"acl": {"enabled": True}},
        },
        timeout=60,
        trust_env=False,
    )
    response.raise_for_status()
    admin = SyncHTTPClient(url=url, api_key=response.json()["result"]["user_key"])
    admin.initialize()
    alice = admin.admin_register_user(account, "alice-ov")["user_key"]
    bob = admin.admin_register_user(account, "bob-ov")["user_key"]
    grants = [
        {"principal": "user:alice-ov", "level": "manage"},
        {"principal": "user:bob-ov", "level": "read"},
    ]
    admin.mkdir(root, acl={"acl_mode": "restricted", "entries": grants})
    # mkdir enqueues directory indexing outside the account task tracker.
    # Drain the disposable server's queue before seeding any shared documents.
    setup = SyncHTTPClient(url=url, api_key=key)
    setup.initialize()
    setup.wait_processed()
    setup.close()
    effective = admin.acl_get(root)
    assert effective["acl_mode"] == "restricted", "Check directory indexing and ACL setup"
    assert effective["effective_entries"] == grants
    return config, workspace, admin, alice, bob


def smoke() -> None:
    config, workspace, admin, alice, bob = prepare()
    url = config["url"]
    root = config["directory"]
    key = os.environ["AGL_TEST_ROOT"]
    work = workspace.parent
    owner = SyncHTTPClient(url=url, api_key=alice)
    owner.initialize()
    owner.write(root + "/guide.md", "Guide", options={"defer_processing": True})
    owner.write(
        "viking://user/alice-ov/memories/preference.md",
        "Private preference",
        options={"defer_processing": True},
    )
    owner.create_session(session_id="demo")
    owner.add_message("demo", "user", content="Hello support")
    owner.close()

    def cli(credential: str, *args: str, error: str = "") -> dict:
        env = {k: v for k, v in os.environ.items() if k != "AGL_TEST_ROOT"}
        env[config["credential_env"]] = credential
        run = subprocess.run(
            [sys.executable, "-m", "agl.cli", "--config", str(workspace), *args],
            capture_output=True,
            env={**env, "PYTHONUTF8": "1"},
            timeout=60,
        )
        raw = (run.stdout + run.stderr).decode()
        assert credential not in raw and key not in raw
        if error:
            assert run.returncode and json.loads(raw)["error"] == error, raw
            assert "refund" not in raw and "example.org" not in raw and "fourteen" not in raw
        else:
            assert run.returncode == 0, raw
        return json.loads(raw)

    report = cli(alice, "doctor")
    print("Connected", report, flush=True)
    for scope, path, expected in (
        ("shared", "guide.md", "Guide"),
        ("memories", "preference.md", "Private preference"),
        ("sessions", "demo", "Hello support"),
    ):
        assert path in str(cli(alice, "list", scope))
        assert expected in str(cli(alice, "open", scope, path))
        print("Read", scope, flush=True)
    assert "preference.md" not in str(cli(bob, "list", "memories"))
    assert "demo" not in str(cli(bob, "list", "sessions"))
    path = work / "rule.txt"
    args = (
        "save",
        "kb",
        "refund",
        "--original",
        "https://kb.example.org/27",
        "--file",
        str(path),
        "--version",
    )
    path.write_text("seven", encoding="utf-8")
    first = cli(alice, *args, "1")
    assert first["status"] == "created"
    path.write_text("fourteen", encoding="utf-8")
    assert cli(alice, *args, "2")["status"] == "updated"
    name = first["uri"].rsplit("/", 1)[-1]
    second = cli(bob, "open", "shared", name)
    assert second["content"] == "fourteen" and second["original"] == "https://kb.example.org/27"
    assert [item["version"] for item in second["history"]] == [1, 2]
    print("Reopened two revisions as the reader", flush=True)
    admin.acl_revoke(root, "user:bob-ov")
    cli(bob, "open", "shared", name, error="forbidden")
    cli("invalid-test-credential", "doctor", error="credentials")
    admin.close()
    print("Access revoked. Invalid key distinguished.", flush=True)


if __name__ == "__main__":
    smoke()
