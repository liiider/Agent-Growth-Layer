"""Acceptance tests for one workspace across distinct CLI invocations."""

import json
import threading

from conftest import DATASET

from agl.config import Workspace
from agl.intake import watch


def test_agent_views_share_one_handbook_and_revision_history(lab):
    lab.docs = lab.docs[:1]
    lab.run("sync", "once")
    handbook = lab.sources["ragflow"]
    handbook["agents"] = [handbook.pop("agent"), "after-sales"]

    # A new view must see the existing record before another scan runs.
    sales = lab.run("inbox", "--agent", "after-sales")["items"]
    assert [item["source"] for item in sales] == ["ragflow"]
    assert sales[0]["agents"] == ["support", "after-sales"] and sales[0]["agent"] is None
    assert sales[0]["version"] == 1
    assert {item["source"] for item in lab.run("inbox", "--agent", "support")["items"]} == {
        "mem0",
        "ragflow",
    }
    assert len(lab.run("inbox")["items"]) == 2

    lab.docs[0] = ("same", 3000, "十四天".encode())
    lab.run("sync", "once", "ragflow")
    assert lab.doc_writes == 3
    key = sales[0]["key"]
    support = lab.run("show", "ragflow", key, "--agent", "support")
    other = lab.run("show", "ragflow", key, "--agent", "after-sales")
    assert support == other
    assert other["original"] == sales[0]["original"] and len(other["history"]) == 2
    assert other["content"]["text"] == "十四天"

    handbook["agents"] = ["support"]
    lab.calls.clear()
    assert lab.run("inbox", "--agent", "after-sales")["items"] == []
    hidden = lab.run("show", "ragflow", key, "--agent", "after-sales", code=1)
    assert hidden["error"] == "not_visible" and not lab.calls
    lab.docs[0] = ("same", 4000, "二十一天".encode())
    lab.run("sync", "once", "ragflow")
    latest = lab.run("show", "ragflow", key, "--agent", "support")
    assert latest["version"] == 3 and latest["content"]["text"] == "二十一天"
    assert latest["agent"] == "support" and latest["agents"] == ["support"]

    handbook["agents"] = []
    assert lab.run("inbox", "--source", "ragflow", "--agent", "support")["items"] == []
    assert lab.run("show", "ragflow", key)["history"] == latest["history"]


def test_ragflow_opens_only_the_requested_document_under_the_member_grant(lab):
    lab.run("sync", "once", "ragflow")
    assert all("id" not in params for _, _, params, _ in lab.calls)
    lab.calls.clear()
    doc = lab.run("show", "ragflow", "document:next")
    assert doc["content"]["base64"] == "//4="
    assert [(path, params.get("id"), token) for _, path, params, token in lab.calls] == [
        (DATASET, "next", "test-ragflow-read"),
        (DATASET + "/next", None, "test-ragflow-read"),
    ]


def test_ragflow_linked_files_resume_as_one_document_per_id(lab):
    # The fixture serves one association per page, including the repeated ID.
    lab.docs.insert(1, lab.docs[0])
    lab.fail_page = 3
    failed = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert failed["confirmed"] == 1 and failed["error"] == "rate_limited"
    lab.fail_page = None
    complete = lab.run("sync", "once", "ragflow")["sources"]["ragflow"]
    assert complete["stored"] == complete["available"] == 2
    assert sum(path == DATASET + "/same" for _, path, _, _ in lab.calls) == 1
    items = lab.run("inbox", "--source", "ragflow")["items"]
    assert [row["object_id"] for row in items] == ["same", "next"]
    assert all(row["title"] == "政策" for row in items)
    assert lab.run("show", "ragflow", "document:same")["version"] == 1

    lab.docs[:2] = [("same", 3000, b"revision")] * 2
    lab.run("sync", "once", "ragflow")
    detail = lab.run("show", "ragflow", "document:same")
    assert detail["version"] == 2 and detail["content"]["text"] == "revision"


def test_ragflow_repeated_page_cannot_withdraw_an_unseen_document(lab, monkeypatch):
    first = lab.run("sync", "once", "ragflow")["sources"]["ragflow"]
    respond = lab.respond

    def replay(request):
        if request.url.path == DATASET and request.url.params.get("page") == "2":
            request.url = request.url.copy_set_param("page", "1")
        return respond(request)

    monkeypatch.setattr(lab, "respond", replay)
    failed = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert failed["error"] == "incomplete" and not failed["withdrawn"]
    assert failed["last_success"] == first["last_success"]


def test_ragflow_conflicting_link_rows_are_not_merged(lab):
    lab.docs.append(("same", 4000, b"changed"))
    failed = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert failed["error"] == "incomplete" and failed["available"] == 0


def test_ragflow_http_200_denial_and_authorized_empty_have_different_effects(lab):
    first = lab.run("sync", "once", "ragflow")["sources"]["ragflow"]
    lab.docs.clear()
    lab.read_denied.add("test-ragflow-read")
    assert lab.run("show", "ragflow", "document:same", code=1)["error"] == "not_visible"
    lab.read_denied.add("test-ragflow-sync")
    status = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert status["error"] == "source_forbidden"
    assert status["last_success"] == first["last_success"]
    assert status["stored"] == 2 and status["withdrawn"] == status["available"] == 0
    lab.read_denied.clear()
    empty = lab.run("sync", "once", "ragflow")["sources"]["ragflow"]
    assert not empty["error"] and empty["stored"] == empty["withdrawn"] == 2
    assert empty["available"] == 0


def test_backfill_new_and_changed_without_duplicates(lab):
    done = lab.run("sync", "once")["sources"]
    assert done["ragflow"]["available"] == 2 and done["mem0"]["available"] == 1
    assert lab.doc_writes == 3
    lab.run("sync", "once")
    assert lab.doc_writes == 3
    items = lab.run("inbox", "--agent", "support")["items"]
    assert {item["key"] for item in items} == {"memory:same", "document:same", "document:next"}
    memory = lab.run("show", "mem0", "memory:same")
    assert memory["agent"] == "support" and memory["agents"] == ["support"]
    assert memory["content"]["memory"]["memory"] == "邮件"
    assert memory["content"]["history"][0]["new_memory"] == "短信"
    assert lab.run("show", "ragflow", "document:next")["content"]["base64"] == "//4="
    lab.docs[0] = ("same", 3000, "十四天".encode())
    lab.docs.append(("later", 4000, b"new"))
    lab.memory.update(memory="电话", updated_at="2026-02-01T00:00:00Z")
    assert lab.run("show", "ragflow", "document:same", code=1)["error"] == "not_visible"
    lab.run("sync", "once")
    doc = lab.run("show", "ragflow", "document:same")
    assert doc["content"]["text"] == "十四天" and doc["original"].endswith("/documents/same")
    assert doc["version"] == 2 and doc["received_at"] and len(doc["history"]) == 2
    assert lab.run("show", "mem0", "memory:same")["content"]["memory"]["memory"] == "电话"
    assert len(lab.run("inbox", "--source", "ragflow")["items"]) == 3
    lab.docs[0] = ("same", 1000, b"old")
    report = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert report["error"] == "stale" and report["last_success"] and report["action"]
    lab.docs[0] = ("same", 3000, "十四天".encode())
    lab.run("sync", "once", "ragflow")
    assert lab.run("show", "ragflow", "document:same")["version"] == 2


def test_resume_after_confirmed_page_and_after_failed_target(lab):
    lab.fail_page = 2
    first = lab.run("sync", "once", code=1)["sources"]
    assert first["ragflow"]["error"] == "rate_limited"
    assert first["ragflow"]["confirmed"] == 1 and first["mem0"]["available"] == 1
    assert not first["ragflow"]["last_success"]
    lab.calls.clear()
    lab.fail_page = None
    lab.fail_write = True
    failed = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert failed["confirmed"] == 1 and lab.calls[0][2]["page"] == "2"
    lab.fail_write = False
    lab.calls.clear()
    result = lab.run("sync", "once", "ragflow")["sources"]["ragflow"]
    assert lab.calls[0][2]["page"] == "2" and result["available"] == 2
    assert result["last_success"] and not result["error"]


def test_live_permission_delete_and_controls(lab, monkeypatch):
    handbook = lab.sources["ragflow"]
    handbook["agents"] = [handbook.pop("agent"), "after-sales"]
    lab.run("sync", "once")
    lab.read_denied.add("test-mem0-read")
    assert lab.run("show", "mem0", "memory:same", code=1)["error"] == "not_visible"
    assert all(row["source"] == "ragflow" for row in lab.run("inbox")["items"])
    lab.read_denied.clear()
    lab.authorized = False
    assert lab.run("inbox", code=1)["error"] == "forbidden"
    lab.authorized = True
    monkeypatch.setenv("AGL_OV_KEY", "test-bob-ov")
    assert not lab.run("inbox")["items"]
    handbook["readers"]["bob"] = "RAGFLOW_BOB"
    monkeypatch.setenv("RAGFLOW_BOB", "test-ragflow-bob")
    assert lab.run("show", "ragflow", "document:same", "--agent", "after-sales")["version"] == 1
    lab.read_denied.add("test-ragflow-bob")
    for agent in ("support", "after-sales"):
        assert lab.run("inbox", "--agent", agent)["items"] == []
        denied = lab.run("show", "ragflow", "document:same", "--agent", agent, code=1)
        assert denied["error"] == "not_visible"
    assert lab.run("show", "ragflow", "document:same", code=1)["error"] == "not_visible"
    monkeypatch.setenv("AGL_OV_KEY", "test-alice-ov")
    assert lab.run("show", "ragflow", "document:same", "--agent", "after-sales")["version"] == 1
    lab.memory = None
    assert lab.run("show", "mem0", "memory:same", code=1)["error"] == "not_visible"
    removed = lab.run("sync", "once", "mem0")["sources"]["mem0"]
    assert removed["withdrawn"] == 1 and removed["available"] == 0
    lab.run("sync", "pause", "ragflow")
    lab.calls.clear()
    lab.run("sync", "once")
    assert not any(host.startswith("ragflow") for host, *_ in lab.calls)
    lab.run("sync", "resume", "ragflow")
    lab.run("sync", "once")
    assert len(lab.run("inbox")["items"]) == 2
    lab.run("sync", "disable", "ragflow")
    lab.calls.clear()
    lab.run("sync", "once")
    assert lab.calls and not lab.run("inbox")["items"]
    lab.run("show", "ragflow", "document:same", code=1)
    assert not any(host.startswith("ragflow") for host, *_ in lab.calls)


def test_reference_only_and_no_implicit_associations(lab):
    for source in lab.sources.values():
        source["retention"] = "reference"
    del lab.sources["mem0"]["agent"]
    lab.run("sync", "once")
    assert len(lab.run("inbox", "--agent", "support")["items"]) == 2
    doc = lab.run("show", "ragflow", "document:same")
    assert doc["content"] is None and doc["original"].endswith("/same")
    assert "memory:same" in str(lab.run("inbox", "--source", "mem0"))
    assert all(path in ("/memories", DATASET) for _, path, *_ in lab.calls)
    assert all(s not in str(lab.files) for s in ("邮件", "短信", "七天", "政策"))
    origins = [
        json.loads(raw)["origin"] for path, raw in lab.files.items() if path.endswith(".state.json")
    ]
    assert {(o["source"], o["scope"]) for o in origins} == {
        ("mem0", "customer"),
        ("ragflow", "policies"),
    }


def test_reject_ambiguous_credentials_and_scope(lab):
    source = lab.sources["mem0"]
    source["agents"] = ["after-sales"]
    assert lab.run("sync", "once", code=1)["error"] == "invalid"
    del source["agent"]
    for invalid in (["support", "support"], ["not valid"], "support", [None]):
        source["agents"] = invalid
        assert lab.run("sync", "once", code=1)["error"] == "invalid"
    source["agents"] = ["support"]
    lab.sources["duplicate"] = {
        **source,
        "agents": ["after-sales"],
        "credential_env": "SECOND_SYNC",
        "readers": {"alice": "SECOND_READ"},
    }
    assert lab.run("sync", "once", code=1)["error"] == "invalid"
    del lab.sources["duplicate"]
    source["readers"]["alice"] = source["credential_env"]
    assert lab.run("sync", "once", code=1)["error"] == "invalid"
    assert not lab.calls


def test_lost_receipt_after_target_commit_replays_without_duplicate(lab):
    lab.lose_receipt = True
    failed = lab.run("sync", "once", "mem0", code=1)["sources"]["mem0"]
    assert failed["error"] == "unavailable" and failed["confirmed"] == failed["stored"] == 0
    lab.lose_receipt = False
    lab.run("sync", "once", "mem0")
    assert lab.run("show", "mem0", "memory:same")["version"] == 1
    assert len([uri for uri in lab.files if uri.endswith(".record.json")]) == 1


def test_lost_worker_access_and_drifted_page_have_distinct_recovery(lab):
    lab.run("sync", "once")
    lab.read_denied.add("test-mem0-sync")
    lab.fail_page = 2
    status = lab.run("sync", "once", code=1)["sources"]
    assert status["mem0"]["error"] == "source_forbidden" and status["mem0"]["stored"] == 1
    assert status["mem0"]["available"] == 0
    lab.run("show", "mem0", "memory:same", code=1)
    lab.docs.pop()
    lab.fail_page = None
    changed = lab.run("sync", "once", "ragflow", code=1)["sources"]["ragflow"]
    assert changed["error"] == "incomplete" and changed["withdrawn"] == 0
    lab.read_denied.clear()
    complete = lab.run("sync", "once")["sources"]
    assert complete["ragflow"]["withdrawn"] == 1 and complete["mem0"]["available"] == 1


def test_capped_results_are_not_a_deletion_signal(lab):
    lab.sources["mem0"]["retention"] = "reference"
    lab.run("sync", "once", "mem0")
    lab.memory = [dict(lab.memory, id=str(i)) for i in range(1000)]
    limited = lab.run("sync", "once", "mem0")["sources"]["mem0"]
    assert limited["limited"] and limited["withdrawn"] == 0 and limited["action"]
    assert lab.run("inbox", "--source", "mem0")["partial"]
    lab.run("show", "mem0", "memory:same", code=1)


def test_watcher_publishes_completed_pages_and_admin_errors_are_nonzero(lab, monkeypatch):
    stop = threading.Event()
    seen = []

    def publish(name, status):
        assert name == "mem0" and status["last_success"]
        seen.append(status["available"])
        if len(seen) == 1:
            lab.memory = None
        else:
            stop.set()

    lab.config["sync"]["interval_seconds"] = 1
    watch(Workspace.model_validate(lab.config), ["mem0"], shutdown=stop, publish=publish)
    assert seen == [1, 0]
    monkeypatch.delenv("COLLECTOR")
    result = lab.run("sync", "disable", "mem0", code=1)
    assert result["sources"]["mem0"]["error"] == "credentials"
