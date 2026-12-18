"""Version-to-version diagnostics are ancillary and cannot change qualification."""

from copy import deepcopy

import pytest

from benchmark.comparison import compare, separate
from benchmark.protocol import HERE, Record, canonical, sha
from benchmark.recount import read_document, verify_public
from benchmark.registry import locked


def pair() -> tuple[list[Record], list[Record], dict[tuple[str, int], str]]:
    old = {"id": "demo", "index": 0, "order": "012", "arms": {
        "S": {"action": "normal", "prompt_sha256": "same"},
        "E": {"action": "correct", "prompt_sha256": "original"},
    }}
    new = {"id": "demo", "index": 0, "answers": {"012": {
        "S": {"action": "other", "prompt_sha256": "same"},
        "E": {"action": "normal", "prompt_sha256": "edited"},
    }}}
    return [old], [new], {("demo", 0): "correct"}


def test_identical_input_changes_are_distinct_from_edited_questions():
    old, new, key = pair()
    result = separate(old, new, key)
    assert result["identical"]["S"] == {
        "calls": 1, "changed": 1, "gained": 0, "lost": 0,
    }
    assert result["edited"]["E"] == {
        "calls": 1, "changed": 1, "gained": 0, "lost": 1,
    }
    new[0]["answers"]["012"]["S"]["action"] = "correct"
    assert separate(old, new, key)["identical"]["S"]["gained"] == 1


def test_version_comparison_rejects_missing_or_duplicate_rows():
    old, new, key = pair()
    for a, b in ((old * 2, new), (old, new * 2), ([], new), (old, [])):
        with pytest.raises(ValueError):
            separate(a, b, key)
    altered = deepcopy(new)
    altered[0]["answers"]["012"].pop("S")
    with pytest.raises(ValueError):
        separate(old, altered, key)


def test_published_public_records_match_raw_files_and_report():
    checksums = {
        "qwen": "594e4d5f6b18ff4d15dde08a8bd88c58fb4b8ec56205997d5cea3f942ac47fe6",
        "gemma": "1fbc604b1006e4977d10a822d54dce544cdc700c6c40fec54cc48b1db82a19f5",
    }
    docs = []
    for name, digest in checksums.items():
        doc = read_document(HERE / "results" / "v2.1.1" / (name + ".json"))
        assert sha((canonical(doc) + "\n").encode()) == digest
        assert doc["meta"]["target"] == name
        docs.append(doc)
    qwen, gemma = verify_public(docs, locked())
    for result, net, repaired, repeats, failed in (
        (qwen, 13, 9, (45, 44), {"gain_min_5pp", "half_rules_stable"}),
        (gemma, 19, 19, (44, 42), {"exceptions_vs_raw", "half_rules_stable"}),
    ):
        assert result["candidate_hits"] == 48 and result["calls"] == 1440
        assert result["comparisons"]["E-S"]["net"] == net
        assert result["comparisons"]["E-S"]["fixed"] == repaired
        assert tuple(result["arms"][a]["repeat"] for a in "SE") == repeats
        assert result["score"]["E"]["rules_passed"] == 0
        assert {k for k, v in result["checks"].items() if not v} == failed
    for diff in compare(docs).values():
        assert sum(x["calls"] for x in diff["identical"].values()) == 846
        assert sum(x["changed"] for x in diff["identical"].values()) == 0
        assert sum(x["calls"] for x in diff["edited"].values()) == 594
