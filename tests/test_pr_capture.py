"""Capture only public evidence. Projection must not retain chat or commit authors."""

from scripts import capture_pr


def test_project_public_fields_without_descriptions_or_branch_names():
    raw = {
        "number": 2921, "body": "private", "title": "private",
        "created_at": "2026-10-21T11:02:38Z", "closed_at": None,
        "head": {"repo": {"id": 10031701}, "ref": "private", "sha": "a" * 40},
        "base": {"repo": {"id": 10031701}, "sha": "b" * 40},
    }
    value = capture_pr.pull(raw)
    assert value["number"] == 2921 and value["head"] == "a" * 40
    assert value["branch"] == capture_pr.alias("private")
    assert "private" not in str(value)
