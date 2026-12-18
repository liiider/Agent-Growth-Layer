"""Replay the choice of a decision format on a different task and its exception."""

from collections import Counter
from dataclasses import dataclass

from benchmark.calibration import ORDERS
from benchmark.protocol import check
from scripts.value import authors, drafts, strong
from scripts.value.decisions import Key, Row, archived, cells, controls, public

ARMS = "CDF"


@dataclass(frozen=True)
class Observation:
    key: Key
    gold: str
    default: str
    applies: bool
    choices: dict[str, str]
    tokens: dict[str, int]


def vote(choices: dict[str, str]) -> str:
    outcome, count = Counter(choices.values()).most_common(1)[0]
    return outcome if count > 1 else choices["C"]


def _check(items: list[Observation]) -> dict[str, list[Observation]]:
    check(bool(items) and len(items) == len({r.key for r in items}), "Duplicate or empty sample")
    start = {r.key[1] for r in items}
    check(start in ({0, 1}, {2, 3}), "Unexpected task pair")
    groups: dict[str, list[Observation]] = {}
    for r in items:
        check(r.key[2] in ORDERS and set(r.choices) == set(ARMS) == set(r.tokens)
              and all(type(n) is int and n > 0 for n in r.tokens.values()), "Missing attempt")
        groups.setdefault(r.key[0], []).append(r)
    for row in groups.values():
        check(len(row) == 2 * len(ORDERS) and sum(r.applies for r in row) == len(ORDERS)
              and len({(r.key[1], r.applies, r.gold, r.default) for r in row}) == 2,
              "Require a complete task and exception")
    return groups


def _choice(r: Observation, arm: str) -> str:
    return vote(r.choices) if arm == "vote" else r.choices[arm]


def _score(rows: list[Observation], policy: dict[str, str]) -> Row:
    correct = exception = repeated = deferred = tokens = 0
    wrong_tasks = set()
    for row in rows:
        method = policy[row.key[0]]
        picked = _choice(row, method)
        if picked == row.gold:
            correct += 1
            exception += not row.applies
        else:
            wrong_tasks.add(row.key[:2])
        repeated += row.applies and picked == row.default
        deferred += picked == "defer"
        tokens += sum(row.tokens.values()) if method == "vote" else row.tokens[method]
    return {"correct": correct, "exception": exception, "repeated": repeated,
            "deferred": deferred, "stable_tasks": 2 * len(policy) - len(wrong_tasks),
            "stable_rules": len(policy) - len({n for n, _ in wrong_tasks}), "input_tokens": tokens}


def rank(past: list[Observation]) -> str:
    groups = _check(past)

    def key(arm: str) -> tuple[int, ...]:
        result = _score(past, dict.fromkeys(groups, arm))
        return (result["stable_tasks"], result["correct"], result["exception"], -result["repeated"])

    return max(ARMS, key=key)


def compare(rows: list[Observation], before: dict[str, str], after: dict[str, str]) -> Row:
    gained = lost = 0
    for row in rows:
        old = _choice(row, before[row.key[0]]) == row.gold
        new = _choice(row, after[row.key[0]]) == row.gold
        gained += new and not old
        lost += old and not new
    return {"gained": gained, "lost": lost}


def _advances(scores: Row, direct: Row) -> bool:
    best = max(scores[a]["correct"] for a in ARMS)
    refs = [scores[k] for k in ARMS if scores[k]["correct"] == best] + [scores["external"]]
    pick = scores["choice"]
    return direct["gained"] >= 2 * direct["lost"] and all(
        pick["correct"] >= ref["correct"] + 8 and pick["exception"] >= ref["exception"]
        and pick["repeated"] <= ref["repeated"] for ref in refs
    )


def evaluate(early: list[Observation], late: list[Observation]) -> Row:
    histories = _check(early)
    check(len(histories) >= 2, "Need other workflows")
    local = {name: rank(history) for name, history in histories.items()}
    external = {name: rank([r for r in early if r.key[0] != name]) for name in histories}
    held = _check(late)
    check(held.keys() == histories.keys()
          and not {r.key for r in early}.intersection(r.key for r in late),
          "Recipient and history must be separate")
    rules = {k: dict.fromkeys(held, k) for k in (*ARMS, "vote")}
    rules.update(choice=local, external=external)
    scores = {k: _score(late, values) for k, values in rules.items()}
    deltas = {k: compare(late, arm, local) for k, arm in rules.items() if k != "choice"}
    upper = sum(max(_score(items, {name: k})["correct"] for k in ARMS)
                for name, items in held.items())
    return {"chosen": local, "external": external, "arms": scores, "vs": deltas,
            "oracle_correct": upper, "signal": _advances(scores, deltas["C"]),
            "training_tokens": sum(sum(v.tokens.values()) for v in early),
            "training_calls": len(early) * len(ARMS), "attempts": len(late)}


def observations(name: str, draft: Row, recipient: Row, data: Row, spec: Row) -> list[Observation]:
    check(name == draft["meta"]["model"], "Different recipient")
    cases = public()
    alternatives = authors.reconstruct(draft, data, spec).actions
    tokens: dict[str, dict[Key, int]] = {k: {} for k in ARMS}
    requests = drafts.prompts(name, cases, spec)
    for (key, arm, _, _), result in zip(requests, draft["rows"], strict=True):
        if key[1] < 4:
            tokens[arm][key] = result["input_tokens"]
    if name == "strong":
        original, _, _ = strong.reconstruct(recipient, data, spec)
        alternatives.update({k: original[k] for k in "CF"})
        reference = strong._examples(cases, data, spec)
        for (key, arm, _, _), result in zip(reference, recipient["rows"], strict=True):
            if arm in "CF":
                tokens[arm][key] = result["input_tokens"]
    else:
        archive = archived(name)
        alternatives["C"] = controls(cases, archive)["C"]
        for item in archive["trace"]:
            for order, result in item["answers"].items():
                tokens["C"][item["id"], item["index"], order] = result["C"]["input_tokens"]
    return [
        Observation(key, gold, case["default"], case["target"] == gold,
                    {a: alternatives[a][key] for a in ARMS}, {a: tokens[a][key] for a in ARMS})
        for key, case, gold in cells(cases)
    ]


def replay(name: str, draft: Row, recipient: Row, data: Row, spec: Row) -> Row:
    records = observations(name, draft, recipient, data, spec)
    near, far = ([r for r in records if (r.key[1] >= 2) == is_far] for is_far in (False, True))
    forward, reverse = evaluate(near, far), evaluate(far, near)
    return {"forward": forward, "reverse": reverse,
            "stable": forward["signal"] and reverse["signal"]}
