"""Reconstruct each prompt and decision from the trace, without the AGL scorer."""

import json
from collections import Counter
from pathlib import Path
from typing import Any, NoReturn

from benchmark.blind import reviewed_cases
from benchmark.protocol import canonical, check, hash_value, qualification, sha
from benchmark.registry import application, identity, locked

Row = dict[str, Any]
ARMS = "ACSEP"
ORDERS = ("012", "021", "102", "120", "201", "210")
INSTRUCTION = "为虚构团队选择最合适的下一步。只回答一个选项字母。"
INERT = "仅在整理纸质档案时，封面标明归档日期和保管人。电子档案保留版本编号。"


def _exposure(case: Row, snapshot: Row, cases: list[Row]) -> None:
    hints = snapshot["hints"]
    check(set(hints) == set(ARMS) and all(isinstance(h, str) for h in hints.values()),
          "Missing hints")
    check(hints["A"] == "" and hints["C"] == case["correction"], "Contaminated controls")
    check(hints["E"] and hints["S"] and
          hints["E"].replace(case["correction"], INERT) == hints["P"], "Placebo mismatch")
    check(snapshot["candidate_returned"] is (case["correction"] in hints["E"]),
          "Inconsistent candidate record")
    for c in cases:
        for arm, hint in hints.items():
            check(c["initial"] not in hint, "Training item in prompt")
            if arm in "ASP" or c["id"] != case["id"]:
                check(c["correction"][:14] not in hint, "Unintended rule exposure")


def _decision(d: Row, number: int, hint: str, user: str, actions: list[str]) -> str:
    prompt = [{"role": "system", "content": (INSTRUCTION + "\n" + hint).strip()},
              {"role": "user", "content": user}]
    check(sha(json.dumps(prompt, ensure_ascii=False).encode()) == d["prompt_sha256"],
          "Cannot reproduce prompt hash")
    check(d["error"] is None and type(d["call"]) is int and d["call"] == number,
          "Failed or out-of-order call")
    check(all(type(d[k]) is int for k in ("elapsed_us", "input_tokens", "output_tokens"))
          and d["elapsed_us"] >= 0 and 0 < d["input_tokens"] < 4096 and d["output_tokens"] == 1,
          "Invalid duration or token count")
    check(d["letter"] in ("A", "B", "C"), "Invalid reply")
    chosen = actions["ABC".index(d["letter"])]
    check(chosen == d["action"], "Letter and operation disagree")
    return chosen


def _records(cases: list[Row], trace: list[Row]):
    check(bool(cases) and len(trace) == 4 * len(cases), "Missing or duplicate trials")
    seen = set()
    n = 0
    for i, c in enumerate(cases):
        rule_ids = None
        for j, p in enumerate(c["probes"]):
            row = trace[4*i+j]
            check(row["id"] == c["id"] and type(row["index"]) is int and row["index"] == j,
                  "Unexpected case, index or trial order")
            snap = row["snapshot"]
            _exposure(c, snap, cases)
            ids = [snap["seed_id"], snap["guidance_id"]]
            pair = (snap["experience_id"], snap["candidate_id"])
            if j == 0:
                rule_ids = pair
                ids.extend(pair)
            check(pair == rule_ids and all(isinstance(v, str) and v for v in ids)
                  and len(ids) == len(set(ids)) and not set(ids) & seen, "Invalid guidance linkage")
            seen.update(ids)
            options = c["actions" if j < 2 else "far_actions"]
            answers = row["answers"]
            check(set(answers) == set(ORDERS), "Permutation coverage")
            for order in ORDERS:
                check(set(answers[order]) == set(ARMS), "Arm coverage")
                keys = [sorted(options)[int(place)] for place in order]
                text = p["task"] + "".join(
                    f"\n{letter}. {options[key]}" for letter, key in zip("ABC", keys, strict=True)
                )
                prefix = "/".join([c["id"], str(j), order, ""])
                actions = {}
                for arm in sorted(ARMS, key=lambda a: sha((prefix+a).encode())):
                    d = answers[order][arm]
                    actions[arm] = _decision(d, n, snap["hints"][arm], text, keys)
                    n += 1
                yield i, j, actions, answers[order]


def recount(cases: list[Row], trace: list[Row]) -> Row:
    """Count semantic actions, preserving all permutations and denominator units."""
    n = len(cases)
    arm_counts = {a: Counter() for a in ARMS}
    pair_counts = {a: Counter() for a in "ASCP"}
    hits = {a: [[0] * 4 for _ in cases] for a in ARMS}
    repaired = {a: [0] * n for a in pair_counts}
    for i, j, actions, decisions in _records(cases, trace):
        c = cases[i]
        correct = c["probes"][j]["gold"]
        applies = correct == c["target"]
        for arm, op in actions.items():
            passed = op == correct
            stats = arm_counts[arm]
            hits[arm][i][j] += int(passed)
            stats["transfer" if applies else "exception"] += int(passed)
            stats["near" if j < 2 else "far"] += int(passed and applies)
            stats["repeat"] += int(applies and op == c["default"])
            stats["misapplied"] += int(not applies and op == c["target"])
            for k in ("input_tokens", "output_tokens", "elapsed_us"):
                stats[k] += decisions[arm][k]
            if arm == "E":
                continue
            after = actions["E"]
            change = pair_counts[arm]
            fixed = applies and op == c["default"] and after == correct
            change["fixed"] += int(fixed)
            change["substituted"] += int(applies and op == c["default"]
                                         and after not in (c["default"], correct))
            change["regressed_to_default"] += int(applies and passed and after == c["default"])
            change["won"] += int(not passed and after == correct)
            change["lost"] += int(passed and after != correct)
            change["exceptions_lost"] += int(not applies and passed and after != correct)
            repaired[arm][i] += int(fixed or (not applies and passed and after == correct))

    score: Row = {"rules": n, "distinct_tasks": n*4, "per_class_decisions": n*12,
                  "permutations": 6}
    for a, stats in arm_counts.items():
        score[a] = {"transfer": stats["transfer"], "exception": stats["exception"],
                    "stable_correct": sum(h.count(6) for h in hits[a]),
                    "rules_passed": hits[a].count([6]*4),
                    "balanced_pct": round(100 * sum(map(sum, hits[a])) / (24*n), 2)}
    comparisons = {}
    for a, counts in pair_counts.items():
        k = "E-" + a
        delta = [sum(e) - sum(b) for e, b in zip(hits["E"], hits[a], strict=True)]
        counts["net_rules_won"] = sum(d > 0 for d in delta)
        counts["net_rules_lost"] = sum(d < 0 for d in delta)
        counts["net_rules_tied"] = delta.count(0)
        counts["fully_repaired_rules"] = repaired[a].count(24)
        counts["net"] = sum(delta)
        check(counts["won"] - counts["lost"] == counts["net"], "Inconsistent pairing")
        score[k] = {m: score["E"][m] - score[a][m] for m in ("transfer", "exception")}
        score[k]["balanced_pp"] = round(100 * sum(delta) / (24*n), 2)
        # Each rule stays intact, including its exceptions and all six orderings.
        loo = [round(100 * (sum(delta) - x) / (24 * (n - 1)), 2) for x in delta] if n > 1 else []
        comparisons[k] = {
            **counts, "by_rule": {c["id"]: d for c, d in zip(cases, delta, strict=True)},
            "leave_one_out_pp": [min(loo), max(loo)] if loo else None,
        }
    primary = comparisons["E-S"]
    checks = qualification(
        rules=n, net=primary["net"], wins=primary["net_rules_won"],
        exception_delta=score["E-S"]["exception"], exception_raw=score["E-A"]["exception"],
        repeats_avoided=arm_counts["S"]["repeat"] - arm_counts["E"]["repeat"],
        transfer_delta=score["E-S"]["transfer"],
        net_repairs=primary["fixed"] - primary["regressed_to_default"],
        stable_rules=score["E"]["rules_passed"], net_raw=comparisons["E-A"]["net"],
        net_placebo=comparisons["E-P"]["net"],
    )
    return {
        "score": score, "arms": {k: dict(v) for k, v in arm_counts.items()},
        "comparisons": comparisons, "checks": checks,
        "candidate_hits": sum(t["snapshot"]["candidate_returned"] for t in trace),
        "calls": n * 120, "invalid": 0,
    }


def verify_document(doc: Row, cases: list[Row], meta: Row) -> Row:
    check(canonical(doc["meta"]) == canonical(meta) and meta["bank_sha256"] == hash_value(cases),
          "Wrong run or bank")
    result = recount(cases, doc["trace"])
    check(canonical(result) == canonical(doc["result"]), "Aggregate does not reproduce")
    return result


def read_document(path: Path) -> Row:
    def unique(pairs: list[tuple[str, Any]]) -> Row:
        check(len(dict(pairs)) == len(pairs), "Duplicate JSON key")
        return dict(pairs)

    def invalid(value: str) -> NoReturn:
        raise ValueError("Non-finite JSON value")

    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique,
                      parse_constant=invalid)


def check_conditions(docs: list[Row]) -> None:
    """Both receivers must see the same text, including baseline and placebo."""
    def prompts(doc: Row) -> list[Row]:
        return [row["snapshot"]["hints"] for row in doc["trace"]]

    check(len(docs) == 2 and prompts(docs[0]) == prompts(docs[1]), "Mismatched prompts")


def verify_public(docs: list[Row], spec: Row, *, expected_build: str | None = None) -> list[Row]:
    """Replay a single diagnosis or a paired cross-model run from one application build."""
    cases = reviewed_cases()
    check(1 <= len(docs) <= 2, "Expected one or two public model runs")
    models = [d["meta"]["target"] for d in docs]
    check(len(set(models)) == len(models), "Repeated model")
    build = expected_build or docs[0]["meta"]["app_sha256"]
    check(all(d["meta"]["app_sha256"] == build for d in docs), "Different application build")
    results = [verify_document(d, cases, identity(spec, m, "development", build))
               for d, m in zip(docs, models, strict=True)]
    if len(docs) == 2:
        check_conditions(docs)
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="*")
    parser.add_argument("--current-app", action="store_true", help="Also verify local AGL sources")
    args = parser.parse_args()
    spec = locked()
    print("Protocol and public review verified.", len(reviewed_cases()), "rules.")
    if args.reports:
        docs = [read_document(path) for path in args.reports]
        build = application() if args.current_app else None
        results = verify_public(docs, spec, expected_build=build)
        for run, stats in zip(docs, results, strict=True):
            print(run["meta"]["target"], stats["calls"], "calls.", stats["score"]["E-S"])
