from collections import defaultdict

import pytest

from scripts.value import positive as p
from scripts.value import positive_inputs as feed


class Fake:
    def __init__(self):
        self.library = defaultdict(list)

    def add(self, text, user_id, infer, metadata):
        assert not infer
        item = {"memory": text, "metadata": metadata, "user_id": user_id}
        self.library[user_id].append(item)
        return {"results": [item]}

    def get_all(self, user_id, limit):
        return {"results": self.library[user_id][:limit]}

    def search(self, text, user_id, limit, rerank):
        assert not rerank and limit == 3
        items = sorted(self.library[user_id], key=lambda row: row["memory"] != text)
        return {"results": items[:limit]}


def test_mem0_filters_and_raw_contents_used_for_both_policies():
    cases = [{"id": str(i), "fold": i, "workflow": "flow", "role": "linked",
              "signs": {"start": ("lt", "gt")[i % 2]}, "expert": "left"} for i in range(5)]
    memory = Fake()
    labels = {str(i): ("left", "right")[i % 2] for i in range(2, 5)}
    corpus = p.history(0, cases, labels)
    stored, timing = feed.stage(memory, 0, corpus)
    assert stored == corpus and timing["patterns"] == 2
    row = cases[0]
    prompt, log = feed.route(memory, row, stored, "Is A first?", ["A", "B"])
    assert set(prompt) == {"M", "F"} and all(log["picks"][k] == "left" for k in p.SHORTCUTS)
    assert set(log["hits"]) == corpus["flow"].keys()
    assert "Verified examples" in prompt["M"][1]["content"]
    assert "Verified examples" not in prompt["F"][1]["content"]
    assert "0" not in str(prompt["F"])
    assert all(isinstance(t, int) and t >= 0 for t in log["times"].values())
    assert len(memory.library) == 1
    prompt, log = feed.route(memory, {**row, "fold": 3}, {}, "Is A first?", ["A", "B"])
    assert prompt["M"] == prompt["F"] and not log["hits"]
    old = next(iter(memory.library.values()))
    old[0]["memory"] = "another"
    with pytest.raises(ValueError):
        feed.route(memory, row, stored, "Is A first?", ["A", "B"])


def test_only_unambiguous_title_outcomes_go_to_the_respective_side():
    assert feed.winner(["Blue", "Green"], ["Green"]) == "right"
    assert feed.winner(["Blue", "Green"], ["Green", "Blue"]) == "neither"
    assert feed.winner(["Blue", "Green"], ["Red"]) == "neither"
