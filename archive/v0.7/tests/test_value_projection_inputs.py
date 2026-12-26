from scripts.value import projection_inputs as feed


def item(i, flip=False):
    left, right = ("X", "Y") if not flip else ("Y", "X")
    text = f"Which title came out first, {left} or {right}?"
    books = ["X\nIt was published 1912.", "Y\nIt was published 1970.",
             "Third\nRecord.", "Fourth\nBook.", "Fifth\nMore."]
    return {"id": str(i), "question": text, "passages": {"B": books}}


def test_plans_are_selected_on_headers_and_evaluated_equal_to_replay():
    cases, options = [], {}
    items = {}
    for i in range(10):
        candidate = item(i, i % 2 != 0)
        record = feed.describe(candidate, i, i % 5)
        assert record is not None
        row, titles = record
        options[row["id"]] = {"options": titles, "references": ["X"]}
        cases.append(row)
        items[row["id"]] = candidate
    data, stats = feed.resolve(cases, items, options)
    assert len(stats) == 5 and len(data) == 10
    for i, result in enumerate(data):
        assert result["decisions"]["G"] == ("right" if i % 2 else "left")
        assert result["probes"]["G"]["opened"] == [0, 1]
        assert result["probes"]["G"]["bytes"] < result["bytes"]
        assert result["probes"]["D"]["opened"] == [0, 1]
        assert result["probes"]["G"]["policy"] == "own.first"


def test_no_history_opens_only_headers_without_charging_any_user_for_a_body():
    inputs = item(0)
    entry = feed.instant(inputs, [], "G")
    assert entry["opened"] == [] and entry["policy"] is None and entry["decision"] is None
    assert entry["bytes"] > 0
    odd = {**inputs, "question": "Something else?"}
    assert feed.describe(odd, 10, 2) is None
