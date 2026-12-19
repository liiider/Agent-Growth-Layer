from scripts.value import field_spans as spans
from scripts.value.answer_scoring import tokenize


def test_no_answer_outside_passages_and_repeated_title_is_one_candidate():
    docs = ["Wind Hill (film)\nThis film was directed by Eve Bright in 2001.",
            "Eve Bright\nEve Bright (born 10 January 1960) is a director."]
    seen = spans.options("Who directed Wind Hill? Is the answer Chris Wrong?", docs)
    assert ("chris", "wrong") not in seen
    for value in ("Wind Hill", "Eve Bright", "2001", "10 January 1960"):
        assert tokenize(value) in seen
    assert seen[tokenize("Eve Bright")].documents == {0, 1}
    assert seen[tokenize("Eve Bright")].titles == {1}
    assert len(set(len(v.features) for v in seen.values())) == 1
    assert all(type(v) in (bool, int, float) for row in seen.values() for v in row.features)
    assert spans.options("", []) == {}
    assert not spans.options("Who?", ["nothing here."])


def test_questions_and_position_change_features_without_inventing_answers():
    docs = ["Rain\nMade in New York on March 2, 2020. \n", "People\nAnother Place."]
    first = spans.options("Where was Rain made?", docs)
    second = spans.options("When was Rain made?", docs)
    reverse = spans.options("When was Rain made?", docs[::-1])
    assert set(first) == set(second) == set(reverse)
    assert first[("new", "york")].features != second[("new", "york")].features
    m = ("march", "2", "2020")
    assert second[m].features != reverse[m].features
    for key in first:
        assert any(spans.contains(tokenize(p), key) for p in docs)
    assert not spans.contains(("1", "2"), ()) and spans.contains(("1", "2"), ("2",))
    assert not spans.contains(("1", "2", "3"), ("1", "3"))


def test_bound_number_of_candidates_and_ignore_unresolved_text():
    seen = spans.options("When?", ["Unknown\n" + " / ".join(str(i) for i in range(400))])
    assert len(seen) == spans.CAP and ("unknown",) not in seen
    assert ("12",) in seen
