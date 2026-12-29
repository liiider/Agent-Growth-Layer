"""Run against a dedicated local Compose test project. No production key is needed."""

import hashlib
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
        duplicate = {**body, "content": "A second file with the same name"}
        assert owner.post("local/publish", json=duplicate).status_code == 409
        print("Owner published a copy of the public Chinese README", flush=True)
        invitation = result(owner.post("local/invite", json={"user": "review-" + short}))
        claim = {"token": invitation["token"]}
        session2 = result(reader.post("local/join", json={**claim, "remember": True}))
        assert reader.cookies.get("agl_local_session")
        assert session2["member"] == "review-" + short and not session2["admin"]
        assert owner.post("local/join", json=claim).status_code == 401
        listing = result(reader.post("shared/list", json={}))
        assert name in [row["path"] for row in listing["items"]]
        opened = result(reader.post("shared/open", json={"path": name}))
        assert opened["content"] == content
        assert "reader_site" not in opened
        assert saved["sha256"] == opened["sha256"]
        assert reader.post("local/publish", json=body).status_code == 403
        assert reader.post("local/invite", json={"user": "visitor"}).status_code == 403
        assert owner.post("local/publish", json=body).status_code == 409
        print("Reader signed in independently, read the same text and could not write or invite")
        user = session2["member"]
        audience = result(owner.get("local/readers"))
        revision = audience["revision"]
        assert user in audience["readers"] and user not in audience["pending"]
        assert opened["sha256"] == hashlib.sha256(content.encode()).hexdigest()
        amendment = {
            **body,
            "expected_sha256": opened["sha256"],
            "revision": revision,
            "content": content + "\n\nSecond edition.\n",
        }
        updated = result(owner.post("local/publish", json=amendment))
        assert updated["status"] == "updated"
        assert owner.post("local/publish", json=amendment).status_code == 409
        latest = result(reader.post("shared/open", json={"path": name}))
        assert latest["content"] == amendment["content"]
        assert updated["sha256"] == latest["sha256"] != saved["sha256"]
        unchanged = result(
            owner.post("local/publish", json={**amendment, "expected_sha256": latest["sha256"]})
        )
        assert unchanged["status"] == "unchanged"
        pending = result(owner.post("local/invite", json={"user": user}))
        result(owner.post("local/cancel", json={"user": user}))
        assert reader.post("local/join", json={"token": pending["token"]}).status_code == 401
        assert reader.get("session").status_code == 200
        other = result(owner.post("local/invite", json={"user": user}))
        assert (
            reader.post("local/revoke", json={"user": user, "revision": revision}).status_code
            == 403
        )
        result(owner.post("local/revoke", json={"user": user, "revision": revision}))
        assert reader.post("shared/open", json={"path": name}).status_code == 401
        assert reader.post("local/join", json={"token": other["token"]}).status_code == 401
        print("Owner updated the same file, cancelled an invitation and revoked the reader")
        new_link = result(owner.post("local/invite", json={"user": user}))
        result(reader.post("local/join", json={"token": new_link["token"]}))
        assert result(reader.post("shared/open", json={"path": name})) == latest
        result(reader.delete("session"))
        assert reader.get("session").status_code == 401


if __name__ == "__main__":
    smoke()
