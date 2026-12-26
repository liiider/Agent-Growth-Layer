"""Two real loopback sources and an installed AGL wheel. See CONTRIBUTING.md.

The test reads a disposable dataset and memory. Only independent publishers
change the originals, after the first pair of receipts.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from live_openviking import prepare

from agl.config import Workspace
from agl.intake import watch


def run(*, first_days: int = 7, revised_days: int = 14) -> None:
    """Check one shared handbook and one support-only preference across two scans."""
    config, path, admin, alice, bob = prepare()
    del os.environ["AGL_TEST_ROOT"]
    sync = json.loads(Path("workspace.sync.example.json").read_bytes())["sync"]
    sources = sync["sources"]
    sync["sources"] = {name: sources[name] for name in ("handbook", "preferences")}
    sync["interval_seconds"] = int(os.environ.get("AGL_TEST_INTERVAL", "90"))
    sources["handbook"]["scope"] = os.environ["AGL_TEST_RAGFLOW_DATASET"]
    sources["preferences"]["scope"] = "customer"
    for alias, prefix in (("handbook", "RAGFLOW"), ("preferences", "MEM")):
        feed = sources[alias]
        port = int(os.environ[f"AGL_TEST_{prefix}_PORT"])
        feed["url"] = f"http://127.0.0.1:{port}"
        os.environ[feed["credential_env"]] = os.environ[f"AGL_TEST_{prefix}_SYNC"]
        os.environ[feed["readers"]["alice"]] = os.environ[f"AGL_TEST_{prefix}_READ"]
    collector = admin.admin_register_user(config["account"], sync["collector"])["user_key"]
    admin.close()
    os.environ[sync["credential_env"]] = collector
    config["sync"] = sync
    workspace = Workspace.model_validate(config)
    path.write_text(json.dumps(config), encoding="utf-8")

    def cli(*args, member=alice, denied=False, hidden=False):
        # Only pass the member-side credentials to a new CLI invocation.
        env = {k: v for k, v in os.environ.items() if not k.startswith("AGL_")}
        env[config["credential_env"]] = member
        env[sync["credential_env"]] = collector
        if member == alice:
            for feed in sync["sources"].values():
                name = feed["readers"]["alice"]
                env[name] = os.environ[name]
        if denied:
            env["AGL_RAGFLOW_ALICE"] = os.environ["AGL_TEST_RAGFLOW_DENIED"]
        process = subprocess.run(
            [sys.executable, "-m", "agl.cli", "--config", str(path), *args],
            env={**env, "PYTHONUTF8": "1"},
            capture_output=True,
            timeout=60,
        )
        if denied or hidden:
            assert process.returncode == 1 and not process.stdout
            assert json.loads(process.stderr)["error"] == "not_visible"
            return
        assert process.returncode == 0
        return json.loads(process.stdout)

    def read_pair(version, days, preference):
        inbox = cli("inbox", "--agent", "support")
        assert not inbox["partial"] and len(inbox["items"]) == 2
        keys = {item["source"]: item["key"] for item in inbox["items"]}
        sales = cli("inbox", "--agent", "after-sales")
        assert not sales["partial"]
        assert sales["items"] == [item for item in inbox["items"] if item["source"] == "handbook"]
        manual = cli("show", "handbook", keys["handbook"], "--agent", "support")
        assert cli("show", "handbook", keys["handbook"], "--agent", "after-sales") == manual
        memory = cli("show", "preferences", keys["preferences"], "--agent", "support")
        for row in (manual, memory):
            assert row["version"] == version and len(row["history"]) == version
        assert f"Return within {days} days" in manual["content"]["text"]
        assert memory["content"]["memory"]["memory"] == preference
        return {row["source"]: (row["key"], row["original"]) for row in (manual, memory)}

    stop = threading.Event()
    deliveries = dict.fromkeys(sync["sources"], 0)
    originals = {}

    def received(name, status):
        assert not status["error"] and status["last_success"] and not status["limited"]
        deliveries[name] += 1
        if not originals and min(deliveries.values()) >= 1:
            originals.update(read_pair(1, first_days, "Send SMS"))
            print("First pair received. Publish both revisions now.", flush=True)
        if min(deliveries.values()) >= 2:
            stop.set()

    watch(workspace, list(deliveries), shutdown=stop, publish=received)
    assert read_pair(2, revised_days, "Send voice message") == originals
    assert cli("inbox", member=bob)["items"] == []
    key = originals["handbook"][0]
    cli("show", "preferences", originals["preferences"][0], "--agent", "after-sales", hidden=True)
    cli("show", "handbook", key, "--agent", "support", denied=True)

    # Remove just the view, without running another sync.
    sources["handbook"]["agents"] = ["support"]
    path.write_text(json.dumps(config), encoding="utf-8")
    assert cli("inbox", "--agent", "after-sales")["items"] == []
    cli("show", "handbook", key, "--agent", "after-sales", hidden=True)
    assert cli("show", "handbook", key, "--agent", "support")["version"] == 2
    print("Both views shared the same revisions. Unlink and access checks passed.")


if __name__ == "__main__":
    run()
