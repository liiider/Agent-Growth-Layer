import json

import pytest

from research.handoff import blind, packets, score, shop


def test_scores_need_all_fresh_sessions_and_bind_every_input():
    index = json.loads((shop.ROOT / "index.json").read_bytes())
    rows = [{**blind.describe(key, text), "thread": packets.digest(str(i)),
             "usage": {"input_tokens": 110, "output_tokens": 5, "cached_input_tokens": 80},
             "answer": "{}", "ns": 50}
            for i, (key, text) in enumerate(blind.schedule(index))]
    assert len(score.check(index, rows)) == 177
    for invalid in (rows[:-1], [{**rows[0], "thread": rows[1]["thread"]}, *rows[1:]],
                    [*rows[:10], {**rows[10], "prompt": "wrong"}, *rows[11:]]):
        with pytest.raises(ValueError):
            score.check(index, invalid)
    results = score.assess(index, rows)
    assert results["W"]["fallback"] == results["D"]["fallback"] == 50
    assert results["D"]["input"] == 52 * 110
    assert results["T"]["correct"] == 50
    assert results["T"]["exceptions"] == 32
    assert results["T"]["old_pass"] == 16 and not results["T"]["old_misuse"]
    assert results["binding"]["old_misuse"] > 0
    assert results["N"]["correct"] == 0
