"""The execution source supplies observations and scores, never inferred links."""

import pytest
from conftest import ok


def add_activity(remote):
    remote.sources.clear()
    for name in ("dify", "langfuse"):
        scope = (
            {"scope": "customer", "app": "chat"}
            if name == "dify"
            else {"scope": "project", "since": "2026-01-01T00:00:00Z"}
        )
        remote.sources[name] = {
            "kind": name,
            "url": f"https://{name}.example.org",
            **scope,
            "retention": "sealed",
            "credential_env": name.upper() + "_SYNC",
            "readers": {"alice": name.upper() + "_READ"},
        }


def services(request):
    path = request.url.path
    params = request.url.params
    if path.startswith("/v1/"):
        assert params["user"] == "customer"
        if path == "/v1/conversations":
            if "last_id" in params:
                assert params["last_id"] == "c1"
                return ok({"has_more": False, "data": [{"id": "c2", "updated_at": 10}]})
            return ok({"has_more": True, "data": [{"id": "c1", "updated_at": 20}]})
        assert path == "/v1/messages"
        if params["conversation_id"] == "c2":
            return ok({"has_more": False, "data": []})
        if "first_id" in params:
            assert params["first_id"] == "m2"
            return ok(
                {
                    "has_more": False,
                    "data": [{"id": "m1", "conversation_id": "c1", "created_at": 1}],
                }
            )
        return ok(
            {
                "has_more": True,
                "data": [
                    {"id": "m2", "conversation_id": "c1", "created_at": 2, "query": "退货"},
                    {"id": "m3", "conversation_id": "c1", "created_at": 3, "answer": "处理完成"},
                ],
            }
        )
    assert request.headers["langfuse-project-id"] == "project"
    common = {"projectId": "project", "updatedAt": "2026-01-02T00:00:00Z"}
    if path == "/api/public/v2/observations":
        assert "io" in params["fields"] and params["fromStartTime"] and params["toStartTime"]
        if "cursor" not in params:
            return ok({"data": [], "meta": {"cursor": "next"}})
        assert params["cursor"] == "next"
        return ok(
            {
                "data": [
                    dict(id="span", traceId="run", **common, type="TOOL", output="approved"),
                    dict(id="span", traceId="other", **common, type="SPAN", output="pending"),
                ],
                "meta": {},
            }
        )
    assert path == "/api/public/v3/scores"
    assert "subject" in params["fields"] and params["fromTimestamp"] and params["toTimestamp"]
    return ok(
        {
            "data": [
                dict(
                    id="quality",
                    **common,
                    subject={"kind": "observation", "id": "span", "traceId": "run"},
                    dataType="BOOLEAN",
                    value=True,
                ),
                dict(
                    id="note",
                    **common,
                    subject={"kind": "session", "id": "run"},
                    dataType="TEXT",
                    value="x",
                ),
            ],
            "meta": {"cursor": None},
        }
    )


def test_ordered_messages_and_native_trace_links(lab):
    add_activity(lab)
    lab.activity = services
    done = lab.run("sync", "once")["sources"]
    assert done["dify"]["available"] == 2 and done["langfuse"]["available"] == 4
    conversation = lab.run("show", "dify", "conversation:c1")
    messages = conversation["content"]["messages"]
    assert [row["id"] for row in messages] == ["m1", "m2", "m3"]
    assert messages[-1]["answer"] == "处理完成"
    trace = lab.run("inbox", "--trace", "run")
    assert {row["key"] for row in trace["items"]} == {"observation:run:span", "score:quality"}
    assert lab.run("show", "langfuse", "score:quality")["content"]["value"] is True
    assert lab.run("show", "langfuse", "observation:run:span")["content"]["output"] == "approved"


@pytest.mark.parametrize(("kind", "error"), [("langfuse", "incomplete"), ("dify", "source_format")])
def test_bad_pagination_and_wrong_user_scope(lab, kind, error):
    add_activity(lab)

    def broken(request):
        if request.url.path.endswith("observations"):
            return ok({"meta": {"cursor": "loop"}, "data": []})
        if request.url.path == "/v1/messages":
            return ok({"has_more": False, "data": [{"id": "x", "conversation_id": "not-ours"}]})
        return services(request)

    lab.activity = broken
    report = lab.run("sync", "once", kind, code=1)["sources"][kind]
    assert report["error"] == error and report["last_success"] is None
