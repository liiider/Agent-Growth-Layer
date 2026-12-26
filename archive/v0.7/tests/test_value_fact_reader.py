from scripts.value import fact_reader as reader


def test_merged_date_must_be_unique_ordered_and_real_to_be_used():
    expected = {"start": 1900, "end": 1985, "span": 85}
    assert reader.years("Name (born 17 January 190030 May 1985)", "repair") == expected
    assert reader.years("Name (born 17 January 19003 May 1985)", "repair") == expected
    assert not reader.years("Name (born 17 January 190030 May 1985)", "skip")
    for date in ("190031 April 1985", "19000 May 1985", "19901 May 1985", "1900 1 May 1985"):
        assert not reader.split_dates("born 17 January " + date)
    assert not reader.split_dates("born 17 January 19002 Jan 1960 3 Jan 1961")
    assert reader.years("Name (born 1990)", "repair") == {"start": 1990}


def test_recompute_only_unique_comparisons_and_never_invent_an_unobserved_relation():
    facts = [["Film A", "director", "Fa"], ["Film B", "director", "Fb"],
             ["Fa", "date of birth", "1900"], ["Fb", "date of birth", "1920"]]
    assert reader.confirm(("Film A", "Film B"), "linked", {"start": "gt"}, facts) == {
        "start": "lt",
    }
    assert not reader.confirm(("Film A", "Film B"), "linked", {"end": "gt"}, facts)
    assert not reader.confirm(("Film A", "Film B"), "direct", {"start": "gt"}, facts)
    assert not reader.confirm(("Film A", "Film B"), "linked", {"start": "lt"},
                              [*facts, ["Film A", "director", "Fc"]])
    assert not reader.confirm(("Film A", "Film B"), "linked", {"start": "lt"},
                              [*facts, ["Fa", "date of birth", "1901"]])
    assert not reader.confirm(("Film A", "Film B"), "linked", {"start": "lt"},
                              [*facts, ["Fa", "inception", "1901"]])


def test_repair_changes_field_and_human_control_together_with_no_new_passages():
    docs = ["Film A\nDirected by New Person.", "Film B\nDirected by Old Person.",
            "New Person\nNew (born 4 Jan 19605 October 2002).",
            "Old Person\nOld (born 12 May 1970)."]
    question = "Which film's director was born first Film A or Film B?"
    info = reader.alternatives(question, docs)
    assert info["skip"] == {"signs": {}, "expert": None}
    assert info["repair"] == {"signs": {"start": "lt"}, "expert": "left"}
    assert reader.alternatives("No subjects.", docs) == {}
