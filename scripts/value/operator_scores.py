"""Charge each consumer for its own first-use misses and the measured reader fallback."""

from collections import Counter, defaultdict

from benchmark.protocol import check, hash_value
from scripts.value import operator_cache as cache
from scripts.value import positive, positive_study
from scripts.value.decisions import Row, prompt_hash
from scripts.value.strong import MODEL

LOCK = "de5645cc2e0edd74b19aea0d8bc0930969e19cefc03b05d4baa143e4b1a92da5"


def schedule(items: list[Row], intents: Row) -> list[cache.Request]:
    stream = cache.schedule(items, intents)
    digest = hash_value([[x.kind, x.key, prompt_hash(x.prompt)] for x in stream])
    check(digest == LOCK and Counter(x.kind for x in stream) == {"Q": 65, "U": 35, "V": 12},
          "Inputs changed since the protocol was frozen")
    return stream


def index(events: list[cache.Request], calls: list[Row]) -> Row:
    result = {}
    for i, (event, call) in enumerate(zip(events, calls, strict=True)):
        allowed = "ABC" if event.kind == "V" else cache.CHOICES
        check(event.key not in result and (i, event.key, event.kind, prompt_hash(event.prompt))
              == (call["call"], call["key"], call["kind"], call["prompt"])
              and call["letter"] in tuple(allowed) and type(call["input_tokens"]) is int
              and 0 < call["input_tokens"] < 4096 and call["output_tokens"] == 1
              and type(call["elapsed_us"]) is int and call["elapsed_us"] > 0,
              "Changed request, decision or cost")
        result[event.key] = call
    return result


def choices(items: list[Row], reader: Row, calls: Row) -> list[Row]:
    bare = {}
    for i, q in enumerate(items):
        call = reader["calls"][i * 2 + positive.order(q["id"]).index("F")]
        check(call["prompt_sha256"] == q["prompts"]["F"], "Changed first-reader choice")
        bare[q["id"]] = positive.CODES[call["letter"]]
    return cache.process(items, {k: x["letter"] for k, x in calls.items()}, bare)


def bill(q: Row, method: str, decision: Row, readers: Row, grades: Row, calls: Row) -> Row:
    base = cache.BASE[method]
    side, paid = decision["side"], decision["paid"]
    cost = q["extract_us"] + q["times"].get(base, 0) + decision["elapsed_us"]
    inputs = generations = search = inference = 0
    if paid and paid != "F":
        event = calls[paid]
        inputs = event["input_tokens"]
        inference = event["elapsed_us"]
        generations = 1
    fallback = side is None
    if fallback or paid == "F":
        actual = readers["M" if fallback else "F"]
        side = actual["side"]
        inputs += actual["input_tokens"]
        inference += actual["model_us"]
        search += actual["search_us"]
        generations += 1
    return {
        "id": q["id"], "arm": method, "side": side,
        "direct": not fallback and side in positive.SIDES and not (paid and method in "DV"),
        "input_tokens": inputs, "output_tokens": generations, "prompt_sha256": hash_value(decision),
        "elapsed_us": cost + inference + search, "model_us": inference, "search_us": search,
        "finish": "stop", "passages": 0, **grades["marks"][side],
    }


def combine(memory: Row, reader: Row, record: Row) -> list[Row]:
    check(record["protocol"] == cache.PROTOCOL and record["model"] == MODEL
          and record["memory"] == reader["study"] == hash_value(memory)
          and record["reader"] == hash_value(reader["calls"]), "Different baseline")
    items = memory["rows"]
    calls = index(schedule(items, record["intents"]), record["calls"])
    expected = choices(items, reader, calls)
    original = positive_study.paired(items, reader["grades"], reader["calls"])
    for q, fresh, saved, pair in zip(items, expected, record["decisions"], original, strict=True):
        check(saved.keys() == fresh.keys(), "Missing cache policy")
        for method, sample in fresh.items():
            value = saved[method]
            duration = value["elapsed_us"]
            check(type(duration) is int and duration > 0
                  and value == {**sample, "elapsed_us": duration}, "Changed bill or decision")
            pair[method] = bill(q, method, value, pair, reader["grades"][q["id"]], calls)
        if pair["N"]["direct"]:
            pair["Y"] = {**pair["N"], "arm": "Y"}
        else:
            pair["Y"] = {**pair["F"], "arm": "Y",
                         "elapsed_us": pair["F"]["elapsed_us"] + q["times"]["N"]}
    return original


def replay(memory: Row, reader: Row, record: Row) -> Row:
    items = memory["rows"]
    pairs = combine(memory, reader, record)
    setup = sum(r["write_read_us"] for r in memory["folds"].values())
    groups = defaultdict(set)
    for call in record["calls"]:
        groups[call["prompt"]].add(call["letter"])
    arms = {}
    for k in pairs[0]:
        summary = positive_study.summarize([r[k] for r in pairs])
        summary["without_model"] = sum(r[k]["output_tokens"] == 0 for r in pairs)
        if k in cache.BASE:
            summary["first"] = sum(bool(r[k]["paid"]) for r in record["decisions"])
            summary["fallback"] = sum(r[k]["side"] is None for r in record["decisions"])
        arms[k] = summary
    check([arms[k]["first"] for k in "XUVD"] == [11, 35, 12, 12], "Changed cache size")
    x = arms["X"]
    valid = x["direct"] > 0 and 100 * x["direct_correct"] >= 95 * x["direct"]
    results = {}
    for k, before in arms.items():
        if k == "X":
            continue
        measured = positive_study.compare(items, pairs, k, "X")
        passed = (valid and measured["passes_size"] and measured["cheaper"]
                  and x["f1"] >= before["f1"])
        full = before["elapsed_us"] + (0 if k == "F" else setup)
        results[k] = {**measured, "passed": passed,
                      "with_setup": 1 - (x["elapsed_us"] + setup) / full,
                      "including_setup": passed and 2 * (x["elapsed_us"] + setup) <= full}
    return {
        "calls": len(record["calls"]), "setup_us": setup, "unique_prompts": len(groups),
        "inconsistent": sum(len(v) > 1 for v in groups.values()),
        "arms": arms, "vs": results, "main": all(results[k]["passed"] for k in "NY"),
        "reuse": results["U"]["passed"], "history": results["C"]["passed"],
        "over_result_cache": all(results[k]["passed"] for k in "VD"),
    }


def overlay(baseline: Row, chosen: Row) -> list[Row]:
    check(chosen.keys() <= baseline.keys() and all(k == v["id"] for k, v in chosen.items()),
          "Unrecognized task")
    return [chosen.get(k, row) for k, row in baseline.items()]


def whole(memory: Row, reader: Row, record: Row, defaults: Row, groups: Row) -> Row:
    from scripts.value import projection_scores as calc

    pairs = combine(memory, reader, record)
    check(len(defaults) == 1000 and len(pairs) == 246 and groups.keys() == defaults.keys(),
          "Changed denominator")
    versions = {"B": list(defaults.values())}
    for method in pairs[0]:
        results = {r[method]["id"]: r[method] for r in pairs}
        check(len(results) == len(pairs), "Duplicate task")
        versions[method] = overlay(defaults, results)
    held = [groups[k] for k in defaults]
    return {
        "arms": {k: calc.summarize(v) for k, v in versions.items()},
        "vs": {k: calc._vs(v, versions["X"], held) for k, v in versions.items() if k != "X"},
    }
