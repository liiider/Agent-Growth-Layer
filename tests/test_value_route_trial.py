from dataclasses import replace

import pytest

from scripts.value import projection as p
from scripts.value import route_trial as study
from scripts.value import routes as r


def documents():
    return {"id": "task", "question": "Older of Alpha or Beta?", "passages": {"B": [
        "Alpha\nIn 1900 for Gamma", "Beta\nIn 1902 for Delta",
        "Gamma\n1911 - 1950", "Delta\n1910 - 1960", "Other\n981",
    ]}}


def test_new_query_uses_headers_then_the_selected_body_path():
    item = documents()
    flow, key = study.identify(item)
    assert len(key) == 2 and all(len(t) == 64 for t in key)
    altered = {**item, "question": "Older of Delta or Gamma?"}
    assert study.identify(altered) == (flow, key)
    rule = r.Tree(operation=p.Plan("own.first", "left", "right"))
    probe = study.live(item, "T", [], rule)
    assert probe["side"] == "left" and probe["opened"] == [0, 1]
    other = replace(rule, operation=p.Plan("link.first", "left", "right"))
    paired = study.live(item, "U", [], other)
    assert paired["side"] == "right" and paired["opened"] == [0, 1, 2, 3]
    assert study.live(item, "K", [], None)["opened"] == []
    assert study.live(item, "P", [], None)["side"] is None
    with pytest.raises(ValueError):
        study.identify({**item, "question": "Unknown?"})


def test_decision_replay_checks_the_path_and_runtime_separately():
    signs = {"own.first": "lt", "link.first": "gt"}
    case = {"signs": signs,
            "open": {"own": [0, 1], "link": [0, 1, 2, 3]}}
    records = [r.Example(frozenset({"a"}), signs, "left")] * 2
    choice = study.expected(case, frozenset({"a"}), "T", records, r.fit(records))
    assert choice["opened"] == [0, 1]
    study.validate_probe({**choice, "elapsed_us": 1}, choice)
    for edit in ({"side": "right"}, {"elapsed_us": 0}, {"opened": [0, 1, 2]}):
        with pytest.raises(ValueError):
            study.validate_probe({**choice, "elapsed_us": 1, **edit}, choice)
    near = study.expected(case, frozenset({"a"}), "K", records, None)
    assert near["side"] == "left" and near["opened"] == [0, 1, 2, 3]


def test_loading_outcomes_is_limited_to_the_designated_history():
    rows = [{"id": str(n), "fold": n, "workflow": "same", "signs": {"own.first": "lt"}}
            for n in range(5)]
    features = {"same": ["a"]}
    groups = list(range(5))
    observed = []

    def labels(key):
        observed.append(key)
        return "left"

    prior = study.history(0, rows, features, groups, labels)
    assert observed == ["2", "3", "4"] and len(prior) == 3
    observed.clear()
    assert len(study.history(0, rows, features, groups, labels, single=True)) == 1
    assert observed == ["2"]
    with pytest.raises(ValueError):
        study.history(0, rows, features, groups, lambda _: "invalid")


def test_lock_and_replay_renew_the_same_terms_operations_and_exclusion():
    records, items, features = [], {}, {}
    for i, word in enumerate(("alpha1", "alpha2", "alpha3", "alpha4", "alpha5")):
        item = {**documents(), "question": f"Which {word} Alpha or Beta?", "id": str(i)}
        items[str(i)] = item
        name, terms = study.identify(item)
        features[name] = sorted(terms)
        records.append({
            "id": str(i), "workflow": name, "fold": i,
            "signs": {"own.first": "lt", "link.first": "gt",
                      "link.second": "lt", "link.difference": "lt"},
            "open": {"own": [0, 1], "link": [0, 1, 2, 3]},
        })
    run = study.run(records, features, "unseen", lambda _: "left", items=items)
    assert study.run(records, features, "unseen", lambda _: "left", capture=run) == run
    assert all(x["T"]["side"] == "left" for x in run["records"].values())
    run["audit"]["1"]["count"] += 1
    with pytest.raises(ValueError):
        study.run(records, features, "unseen", lambda _: "left", capture=run)
