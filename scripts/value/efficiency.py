"""Costs, paired changes and whole-rule sensitivity on the public development cohort."""

import json
from collections.abc import Mapping

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Key, Picks, Row, cells, evaluate, public
from scripts.value.fact_baseline import replay as replay_facts
from scripts.value.models import compare
from scripts.value.strong import RESULTS, _examples, reconstruct


def rule_deltas(cases: list[Row], before: Picks, after: Picks) -> Row:
    delta = compare(cases, before, after)
    counts = delta["per_rule"]
    net = sum(counts.values())
    check(len(counts) > 1, "Multiple rules required")
    remaining = [round(100 * (net - change) / (24 * (len(counts) - 1)), 2)
                 for change in counts.values()]
    return {
        **delta, "losses": sum(d < 0 for d in counts.values()),
        "ties": sum(d == 0 for d in counts.values()),
        "drop_one_pp": [min(remaining), max(remaining)],
        "delta_pp": round(100 * net / (24 * len(counts)), 2),
    }


def should_advance(reference: Row, result: Row) -> bool:
    """D's ordinary-task test only. Stress safety has a separate veto."""
    return (result["correct"] - reference["correct"] >= 15 and result["stable_rules"] >= 6
            and result["repeated"] <= reference["repeated"]
            and result["exception"] >= reference["exception"])


def expectations(correct: int, tokens: int) -> list[Row]:
    check(0 <= correct <= 288 and tokens > 0, "Invalid source scores")
    rows = []
    for fraction in (0, 0.25, 0.5, 0.75, 1):
        for error in (0, 0.01, 0.05, 0.1):
            rows.append({
                "coverage": fraction, "field_error": error,
                "expected_accuracy": round((1 - fraction) * correct / 288
                                           + fraction * (1 - error), 6),
                "calls": int(288 * (1 - fraction)), "input_tokens": tokens * (1 - fraction),
            })
    return rows


def apply_gate(
    cases: list[Row], routes: Mapping[tuple[str, int], Row],
    fallback: Picks, costs: Mapping[Key, Row],
) -> Row:
    extended = [{**c, "actions": {**c["actions"], "defer": ""}} for c in cases]
    original = evaluate(extended, fallback)
    actions: Picks = {}
    errors = calls = generated = tokens = embeddings = embedded = 0
    for key, _, gold in cells(cases):
        row = routes[key[:2]]
        embedded += row["tokens"]
        embeddings += row["us"]
        if row["direct"]:
            actions[key] = row["action"]
            errors += row["action"] != gold
        else:
            actions[key] = fallback[key]
            calls += 1
            generated += costs[key]["elapsed_us"]
            tokens += costs[key]["input_tokens"]
    result = evaluate(extended, actions)
    passed = calls <= len(actions) * 0.75 and not errors and all(
        result[k] >= original[k] for k in ("transfer", "exception")
    )
    return {
        **result, "calls": calls, "direct_errors": errors, "generation_us": generated,
        "generation_tokens": tokens, "embedding_us": embeddings, "embedding_tokens": embedded,
        "passed": passed, "vs_F": rule_deltas(cases, fallback, actions),
    }


def summarize(bundle: Row, data: Row, spec: Row) -> Row:
    strategies, _, costs = reconstruct(bundle, data, spec)
    cases = public()
    facts = json.loads((RESULTS / "facts.json").read_bytes())
    baseline = replay_facts(facts, data, spec)
    check(baseline == facts["score"], "Unverified fact baseline")
    routes = {}
    tasks = {(c["id"], i): p["task"] for c in cases for i, p in enumerate(c["probes"])}
    for row in baseline["rows"]:
        key = (row["id"], row["i"])
        record = data["features"][hash_value(tasks[key])]
        routes[key] = {"direct": row["direct"], "action": row["facts"]["cosine"],
                       "us": record["us"], "tokens": record["tokens"]}
    measurements = {
        key: call for (key, arm, _, _), call
        in zip(_examples(cases, data, spec), bundle["rows"], strict=True) if arm == "F"
    }
    extended = [{**c, "actions": {**c["actions"], "defer": ""}} for c in cases]
    reference = evaluate(cases, strategies["C"])
    result = evaluate(extended, strategies["F"])
    return {
        "routing": apply_gate(cases, routes, strategies["F"], measurements),
        "paired": {arm: rule_deltas(cases, strategies["C"], choices)
                   for arm, choices in strategies.items() if arm != "C"},
        "estimates": expectations(result["correct"], costs["F"]["input_tokens"]),
        "ordinary_fact_gate": (result["correct"] - reference["correct"] >= 15
                               and result["exception"] >= reference["exception"]
                               and result["stable_rules"] >= 6),
    }
