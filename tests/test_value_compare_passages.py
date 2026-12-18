from scripts.value import compare_passages as reader


def article(name, description):
    return f"{name}\n{name} {description}"


A = article("Painter (film)", "is a 1998 film directed by Nara Small and starring Jo Nun.")
B = article("Sketch", "is a 1991 drama film written and directed by Kim Red.")
C = article("Kim Red", "(June 14, 1911 – April 13, 1988) began in 1938.")
D = article("Nara Small", "(July 5, 1914 — 1970), a director from here.")
DOCS = [A, B, C, D, article("Other", "was born in 1984.")]
SIGNS = {"start": "gt", "end": "lt", "span": "lt"}
QUERY = "Which film has the director who was born first, Painter (Film) or Sketch?"


def test_read_direct_and_related_dates_from_shown_text_only():
    linked = reader.extract(QUERY, DOCS)
    direct = reader.extract("Who was born first, Nara Small or Kim Red?", DOCS)
    assert linked and direct and linked.role == "linked" and direct.role == "direct"
    assert linked.workflow == direct.workflow
    assert linked.signs == direct.signs == SIGNS
    assert linked.options == ("Painter (film)", "Sketch")
    assert linked.expert == direct.expert == "right"
    reverse = reader.extract("Was Kim Red or Nara Small born first?", DOCS[::-1])
    assert reverse and reverse.workflow == direct.workflow and reverse.expert == "left"
    death = reader.extract("Who died earlier, Nara Small or Kim Red?", DOCS)
    assert death and death.workflow != direct.workflow and death.expert == "left"
    later = reader.extract("Who lived longer, Nara Small or Kim Red?", DOCS)
    assert later and later.expert == "right"


def test_require_title_boundaries_and_unambiguous_links():
    assert reader.extract(QUERY, [A]) is None
    assert reader.extract(QUERY, [A, B, A, C, D]) is None
    assert reader.extract("Who was born first, Somebody or Kim?", DOCS) is None
    assert reader.extract("Compare only the movie Painter (film)", DOCS) is None
    for docs in ([A, B, C], [A.replace("directed", "produced"), B, C, D],
                 [A, B, C, D, D], [A, B.replace("Kim Red", "Nara Small"), C, D]):
        parsed = reader.extract(QUERY, docs)
        assert parsed and parsed.signs == {} and parsed.expert is None


def test_avoid_tied_dates_unavailable_fields_and_truncated_anecdotes():
    release = reader.extract("Which film was released earlier, Sketch or Painter?", DOCS)
    assert release and release.signs == {"start": "lt"} and release.expert == "left"
    equal = reader.extract(QUERY, [A, B, C, D.replace("1914", "1911")])
    assert equal and equal.signs["start"] == "eq" and equal.expert is None
    partial = article("Kim Red", "(born 1914) released a book in 1988.")
    absent = reader.extract("Who died later, Kim Red or Nara Small?", [partial, D])
    assert absent and absent.signs == {"start": "eq"} and absent.expert is None
    assert reader.years("A passage that mentions unrelated events in 1934 and 1980.") == {}
    assert reader.years("A (born April 3, 1998) directed in 2018.") == {"start": 1998}
    assert reader.years("A (1900–1901) later.") == {"start": 1900, "end": 1901, "span": 1}
    assert reader.years("A (1900–1890) later.") == {}


def test_literal_headings_punctuation_and_ambiguous_qualifiers():
    third = article("Red: Blue!", "is a 2018 feature film.")
    msg = "Which film came out first, Red: Blue! or Painter?"
    result = reader.extract(msg, [A, third])
    assert result and result.expert == "right" and result.options[1] == "Painter"
    assert reader.extract(msg, [A, third, A.replace("(film)", "(book)")]) is None
    unknown = reader.extract("Who outscored others, Kim Red or Nara Small?", DOCS)
    assert unknown and unknown.expert is None
