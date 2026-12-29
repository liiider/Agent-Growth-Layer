"""Run against a dedicated local Compose test project. No production key is needed."""

import os
import re
import subprocess
from pathlib import Path
from uuid import uuid4

import httpx

ORIGIN = "http://127.0.0.1:8767"
API = ORIGIN + "/api/v1/"


def browser():
    return httpx.Client(
        base_url=API,
        headers={"Origin": ORIGIN, "X-AGL-Request": "studio"},
        trust_env=False,
        timeout=60,
    )


def result(response):
    response.raise_for_status()
    assert response.json()["status"] == "ok"
    return response.json()["result"]


def smoke():
    project = os.environ["AGL_TEST_PROJECT"]
    assert re.fullmatch(r"agltrial[a-z0-9]+", project)
    start = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            project,
            "-f",
            "deploy/local/compose.yaml",
            "exec",
            "-T",
            "studio",
            "python",
            "-m",
            "agl.local",
            "open",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout.strip()
    assert start.startswith(ORIGIN + "/#open=")
    code = {"token": start.split("=", 1)[1]}
    short = uuid4().hex[:8]
    name = "工作区指南-" + short + ".md"
    content = Path("README_CN.md").read_text(encoding="utf-8")
    with browser() as owner, browser() as reader:
        session = result(owner.post("local/open", json=code))
        assert session["local"] and session["admin"]
        assert reader.post("local/open", json=code).status_code == 401
        audience = result(owner.get("local/readers"))
        body = {"name": name, "content": content, "revision": audience["revision"]}
        assert reader.post("local/publish", json=body).status_code == 401
        saved = result(owner.post("local/publish", json=body))
        assert saved["path"] == name
        print("Owner published a copy of the public Chinese README", flush=True)
        invitation = result(owner.post("local/invite", json={"user": "review-" + short}))
        claim = {"token": invitation["token"]}
        session2 = result(reader.post("local/join", json=claim))
        assert session2["member"] == "review-" + short and not session2["admin"]
        assert owner.post("local/join", json=claim).status_code == 401
        listing = result(reader.post("shared/list", json={}))
        assert name in [row["path"] for row in listing["items"]]
        opened = result(reader.post("shared/open", json={"path": name}))
        assert opened["content"] == content
        assert reader.post("local/publish", json=body).status_code == 403
        assert reader.post("local/invite", json={"user": "visitor"}).status_code == 403
        assert owner.post("local/publish", json=body).status_code == 409
        print("Reader signed in independently, read the same text and could not write or invite")


if __name__ == "__main__":
    smoke()
