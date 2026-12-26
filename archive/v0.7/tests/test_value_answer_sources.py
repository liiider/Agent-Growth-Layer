from scripts.value.answer_sources import excerpt, prompts_for, select
from scripts.value.candidates import FIXED, Pool
from scripts.value.ranking import Entry


def test_excerpts_are_bounded_lexical_and_shared_by_all_rankers():
    long = "Team\n" + "context " * 200 + "On Saturday Alice started rowing. " + "树 " * 125
    clipped, cut = excerpt("What sport did Alice try on Saturday?", long)
    assert cut and "rowing" in clipped and clipped.startswith("Team")
    assert len(clipped.encode()) <= 800
    assert excerpt("hello", "short") == ("short", False)
    sample = prompts_for("What?", [long, "proof"], {"R": [0, 1], "S": [0, 1],
                                                       "P": [0, 1], "T": [0, 1]})
    assert sample["passages"]["A"] == []
    assert sample["passages"]["R"] == sample["passages"]["T"]
    assert sample["clipped"]["S"] == 1
    assert "gold" not in sample and "answer" not in sample


def test_sampling_never_uses_successes_or_judgments():
    pool = Pool((0, 1), ((0.0,), (1.0,)), {k: [1, 0] for k in FIXED})
    records = [Entry(pool, frozenset({i % 2}), i % 5) for i in range(140)]
    labels = [f"question-{i}" for i, _ in enumerate(records)]
    picked = select("hotpotqa", labels)
    assert len(picked) == len(set(picked)) == 100
    assert picked == select("hotpotqa", labels[::-1])
    assert picked != select("locomo", labels)
