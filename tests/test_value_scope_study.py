from scripts.value import scope_study as study


def scenario(i, path, role, answer="x"):
    via, op = path.split(".")
    return {"id": str(i), "expert": path, "role": role, "nav": via, "goal": [op], "n": 2,
            "options": {path: "x"}, "verified": answer, "worker": "w1"}


def test_independent_reviewer_of_same_component_can_identify_a_different_roles_mistake():
    feedback = [scenario(0, "director.min_start", "linked", "other")]
    tasks = [scenario(1, "self.min_start", "direct"), scenario(2, "writer.min_start", "linked"),
             scenario(3, "director.min_start", "linked"), scenario(4, "self.min_end", "direct")]
    for row in tasks:
        del row["verified"]
        del row["worker"]
    picks = study.selections(feedback, feedback, tasks)
    assert picks["terminal"] == [None, None, None, "self.min_end"]
    assert picks["path"][1] and picks["path"][2] is None
    assert picks["role"][0] == "self.min_start" and picks["role"][1] is None
    assert picks["exclude_w1"][0] == "self.min_start" and not picks["w1"][0]
    assert picks["only_numbers"] == [t["expert"] for t in tasks]
    assert sum(bool(k) for k in picks["few_values"]) == 1
    assert sum(bool(k) for k in picks["common"]) == 1
    assert study.blocks(feedback, tasks) == ["other_role", "other_path", "same_path", ""]


def test_unavailable_and_ambiguous_readings_are_not_invented_as_counterexamples():
    row = scenario(0, "director.min_start", "linked", "other")
    empty = {**row, "options": {}}
    good = scenario(1, "director.min_start", "linked")
    target = {k: v for k, v in good.items() if k not in ("verified", "worker")}
    assert study.blocks([empty, good], [target, {"id": "2"}]) == ["", ""]
    assert study.blocks([row], [{**target, "options": {}}]) == [""]
    assert study.selections([empty], [empty], [target])["terminal"] == ["director.min_start"]
