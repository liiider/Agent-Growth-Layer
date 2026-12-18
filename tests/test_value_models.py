import copy

import pytest

from scripts.value.decisions import archived, public
from scripts.value.models import examples, replay, sample


def memory_for(cases):
    from scripts.value.memory import lookup

    class Recall:
        def add(self, scope, text):
            pass

        def search(self, scope, task):
            return next((c["correction"] for c in cases if c["id"] == scope), "")

    return lookup(cases, Recall())


def test_new_rows_rebuild_only_original_messages_and_detect_missing_or_reordered():
    cases = public()
    memory = memory_for(cases)
    original = archived("qwen")
    material = list(examples(cases, memory, original))
    assert len(material) == 864
    assert {arm for _, arm, *_ in material} == {"M", "L", "K"}
    for (_, _, order), arm, prompt, codes in material:
        assert len(order) == 3 and set(codes) == set("ABC")
        assert prompt[1]["role"] == "user"
        assert ("未审核" in prompt[0]["content"]) == (arm != "M")

    def choose(prompt, codes):
        return {"elapsed_us": 1000, "input_tokens": 170, "output_tokens": 1, "letter": "C"}

    bundle = sample("qwen", memory, choose)
    report = replay(bundle, memory)
    for arm in "MLK":
        assert report[arm]["correct"] == 96
        assert report[arm]["both"] == 0
        assert report[arm]["same_action"] == 144
        assert report[arm]["stable_rules"] == 0
        assert report[arm]["input_tokens"] == 288 * 170
    for field, value in [("letter", "D"), ("prompt_sha256", "0" * 64),
                         ("output_tokens", 2), ("elapsed_us", -1), ("input_tokens", True)]:
        bad = copy.deepcopy(bundle)
        bad["rows"][0][field] = value
        with pytest.raises(ValueError):
            replay(bad, memory)
    for rows in [bundle["rows"][:-1], bundle["rows"][::-1], bundle["rows"] * 2]:
        with pytest.raises(ValueError):
            replay({**bundle, "rows": rows}, memory)


def test_keyed_memory_cannot_survive_a_change_of_reference():
    memory = memory_for(public())
    memory["rows"][0]["single"]["key"] = "an-unseen-case"
    with pytest.raises(ValueError):
        list(examples(public(), memory, archived("gemma")))
