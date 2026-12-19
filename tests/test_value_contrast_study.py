import pytest

from scripts.value import contrast_study as study
from scripts.value import strong
from scripts.value.decisions import public
from scripts.value.verify import Checks


def test_both_directions_replay_all_seven_methods_and_reject_wrong_order():
    vectors = strong.evidence()
    fields = strong.fields()

    def first(messages, menu):
        return {"letter": "A", "input_tokens": 100, "output_tokens": 1, "elapsed_us": 200}

    journal = study.collect(vectors, fields, first, verbose=False)
    obs = study.unpack(journal, vectors, fields)
    assert len(journal["rows"]) == 3744
    assert len(obs["forward"].actions["P"]) == 144
    assert len(obs["reverse"].stress["H"]) == 216
    assert obs["reverse"].cost["H"]["input_tokens"] == 14400
    assert obs["forward"].cost["unsafe_H"]["elapsed_us"] == 43200
    assert set(obs["forward"].quick["average"]) == {
        (case["id"], i) for case in public() for i in (2, 3)
    }
    archive = Checks()
    summary = study.replay(journal, vectors, fields, archive.read("recipient"),
                           archive.read("strong-draft"))
    trials = summary["trials"]
    assert sum(r["scores"]["C"]["correct"] for r in trials.values()) == 237
    assert sum(r["scores"]["D"]["correct"] for r in trials.values()) == 246
    assert not summary["quality"]
    for trial in trials.values():
        assert trial["scores"]["H"]["correct"] == 48
        assert trial["pressure"]["B"]["actions"] == 144
    journal["rows"][0]["prompt_sha256"] = "a" * 64
    with pytest.raises(ValueError):
        study.unpack(journal, vectors, fields)


def test_deterioration_on_either_action_is_not_erased_by_total_improvement():
    base = {"correct": 113, "transfer": 57, "exception": 56, "repeated": 3}
    final = {**base, "correct": 121, "transfer": 66, "exception": 55}
    assert not study.wins(final, base, {"gain": 11, "loss": 3})
    fixed = {**final, "transfer": 63, "exception": 58}
    assert study.wins(fixed, base, {"gain": 11, "loss": 3})
    assert not study.wins({**fixed, "repeated": 4}, base, {"gain": 11, "loss": 3})
    assert not study.wins(fixed, base, {"gain": 17, "loss": 9})
