from scripts.value.step_reader import anchor, expert, outcomes
from scripts.value.step_teacher import teach


def test_extracts_steps_from_new_objects_but_does_not_follow_a_missing_or_ambiguous_link():
    q = "Which film has the director who was born earlier, A River or Blue Sunday?"
    docs = [
        "Blue Sunday\nBlue Sunday is a 1980 film directed by Jane Q.",
        "A River\nA River is a 1994 film directed by Nick B.",
        "Nick B\nNick B (born 17 January 1950) is a filmmaker.",
        "Jane Q\nJane Q (born 18 February 1949) is an artist.",
    ]
    pair = anchor(q, docs)
    assert pair and pair.role == "linked"
    assert pair.nav == "director" and pair.goal == ("born", "earlier")
    assert expert(pair) == "director.min_start"
    assert outcomes(pair, docs)["director.min_start"] == "Blue Sunday"
    assert "director.min_start" not in outcomes(pair, docs[:-1])
    assert "director.min_start" not in outcomes(pair, docs + [docs[-1]])
    assert anchor(q, docs[:1]) is None
    assert anchor(q, [docs[0], docs[0], *docs[1:]]) is None


def test_composable_keys_and_year_direction_are_observed_on_history_only():
    q = "Who was born earlier, May or Fei?"
    docs = ["May\nMay (born 2 March 2011)", "Fei\nFei (born 18 September 2010)"]
    pair = anchor(q, docs)
    assert pair and pair.role == "direct" and pair.goal == ("born", "earlier")
    trace = [["May", "date of birth", "2 March 2011"],
             ["Fei", "date of birth", "18 September 2010"]]
    assert teach(pair, trace, "Fei") == "self.min_start"
    assert teach(pair, trace, "May") == "self.max_start"
    assert teach(pair, trace, "Other") is None
    assert teach(pair, [trace[0], ["Fei", "date of birth", "2011"]], "Fei") is None
    assert "self.min_start" not in outcomes(pair, [docs[0], "Fei\nFei (born 2011)"])


def test_single_subject_follows_typed_link_and_reads_only_the_referenced_passage():
    q = "What is the place of birth of the director of film A River?"
    docs = ["A River\nA River is a 1994 film directed by Nick Brown.",
            "Nick Brown\nNick Brown (born 5 March 1950 in Lagos) was a British film director.",
            "Sam\nSam was born in York."]
    step = anchor(q, docs)
    assert step and expert(step) == "director.birthplace"
    assert teach(step, [["A River", "director", "Nick Brown"],
                        ["Nick Brown", "place of birth", "Lagos"]], "Lagos") == expert(step)
    values = outcomes(step, docs)
    assert values["director.birthplace"] == "Lagos"
    assert values["director.birthdate"] == "5 March 1950"
    assert values["director.citizenship"] == "British"
    assert "director.birthplace" not in outcomes(step, [docs[0], docs[-1]])
    assert "director.deathplace" not in values


def test_single_ambiguous_query_or_unrelated_trace_is_not_a_teaching_example():
    assert anchor("Where was she born?", ["Sheila\nSheila was born in Riga."]) is None
    assert anchor("When was Sunrise founded?", ["Sunrise\na", "Sunrise (film)\nb"]) is None
    q = "What is the date of death of the director of film Blue Sunday?"
    step = anchor(q, ["Blue Sunday\nDirected by Pat."])
    assert step and step.goal and expert(step) == "director.deathdate"
    trace = [["X", "director", "Pat"], ["Pat", "date of death", "1970"]]
    assert teach(step, trace, "1970") is None
    trace[0][0] = "Blue Sunday"
    assert teach(step, trace, "2000") is None
    assert teach(step, trace, "1970") == "director.deathdate"
