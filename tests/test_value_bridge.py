"""Resolve a cited record with ordinary evidence, independently of the held-out result."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import bridge


def sample():
    return ["Smith\nThe place is Toronto.", "Receipt 22\nIssued by SMITH last week.",
            "London\nCanada", "First\nAnything", "Jones\nOther supplier"]


def test_follow_current_reference_and_do_not_transfer_a_past_outcome():
    docs = sample()
    short, link = bridge.linked("Where was Receipt 22 issued?", docs)
    assert link == [1, 0]
    assert short == [docs[1], docs[0]]
    assert bridge.linked("Receipt 22 mentions Smith", docs) == (docs[:2], [])
    docs[1] = "Receipt 22\nJones and Smith"
    assert bridge.linked("Receipt 22", docs)[1] == [1, 0]
    docs[1] = "Receipt 22\nThe blacksmith knows."
    assert bridge.linked("Receipt 22", docs) == (docs[:2], [])
    docs[1] = "Receipt 22\n" + ("older " * 21) + "Smith " + ("later " * 21)
    short, link = bridge.linked("Receipt 22", docs)
    assert short[0].count("older") == short[0].count("later") == 14
    assert link == [1, 0]
    with pytest.raises(ValueError):
        bridge.linked("Receipt 22", docs[:1])


def test_only_query_words_and_localized_current_titles_reach_the_similarity_lookup():
    terms = bridge.terms("Where was Receipt 22 issued?", sample())
    assert set(terms) == {hash_value(v) for v in ("where", "was", "issued")}
    assert terms == bridge.terms("Where was London issued?", sample())
    assert terms != bridge.terms("Where was Londoner issued?", sample())
    assert terms == sorted(set(terms))


def test_answers_must_appear_in_one_preserved_segment():
    docs = {"B": ["The first", "and last date", "Canada"],
            "P": ["FIRST", "and last date"], "L": ["first … last date"], "F": ["FIRST"]}
    assert bridge.hits(docs, ["first and last"]) == []
    assert bridge.hits(docs, ["last date"]) == ["B", "P", "L"]
    assert bridge.hits(docs, ["CA", "Canada"]) == ["B"]
    assert bridge.hits(docs, ["Yes", "Canada"]) == []
    docs["B"] = ["first last"]
    assert bridge.hits(docs, ["first last"]) == ["B"]


def row(i, kept, relation=None, terms=("store",), group=2):
    return {"id": str(i), "fold": group, "terms": list(terms), "link": relation or [],
            "bytes": {"F": 5, "P": 15, "B": 40, "L": 9}, "hits": list(kept)}


def test_choose_by_footprint_and_local_support_excluding_unsupported_work():
    target = row(0, "", [1, 0], group=0)
    other = [row(i, "BPFL") for i in range(1, 6)]
    history = other + [row(6, "BPL", [1, 0]), row(7, "BL", [1, 0]), row(8, "")]
    assert bridge.choose(target, history, "C") == "L"
    assert bridge.choose(target, history, "K") == "F"
    assert bridge.choose(target, other, "C") == "F"
    assert bridge.choose(target, [row(1, "BL")], "C") == "P"
    assert bridge.choose(target, [row(1, "BL", terms=("factory",))], "K") == "P"
    assert bridge.choose(target, [row(1, "B"), row(2, "B")], "C") == "B"
    assert bridge.choose(target, [row(i, "BF") for i in range(1, 5)] + [row(5, "B")], "C") == "B"
    assert bridge.choose(target, [row(i, "BF") for i in range(1, 6)] + [row(6, "B")], "C") == "F"
    with pytest.raises(ValueError):
        bridge.choose(target, [target], "C")


def test_target_label_never_enters_its_own_selection_or_the_excluded_fold():
    data = [row(i, "BF" if i in (2, 3) else "BL", group=i) for i in range(5)]
    original = deepcopy(data)
    result = bridge.decisions(data)
    assert result["0"]["actions"] == {"C": "B", "K": "F"}
    data[0]["hits"], data[1]["hits"] = ["B"], ["B"]
    assert result["0"]["actions"] == bridge.decisions(data)["0"]["actions"]
    assert result == bridge.decisions(original, result)
    altered = deepcopy(result)
    altered["0"]["actions"]["C"] = "F"
    with pytest.raises(ValueError):
        bridge.decisions(original, altered)
