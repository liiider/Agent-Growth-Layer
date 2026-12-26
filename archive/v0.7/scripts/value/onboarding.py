"""Pay separately for teaching examples and an independent exam at each receiving role."""

from collections import Counter
from collections.abc import Callable

from benchmark.protocol import check, hash_value
from scripts.value import panel_study, probes, review_panel, service_book
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.probe_study import _strip

ARMS = {
    "A": ("all", "all"), "B": ("complete", "all"), "C": ("complete", "pair"),
    "D": ("complete", "fill"), "three": ("balanced.40", "fill"),
    "simple": ("threshold.40", "fill"), "random": ("random.40", "fill"),
    "own": ("complete", "fill"),
}
Ask = Callable[[str], Row]


def pick(exam: list[Row], spare: list[Row], field: str, mode: str, seed: int) -> list[Row]:
    check(mode in ("all", "pair", "fill"), "Unexpected exam policy")
    check(len({q["id"] for q in exam + spare}) == len(exam) + len(spare), "Duplicated exam")
    if mode == "all":
        return [q for q in exam if q["signs"].get(field) in ("lt", "gt")]
    selected = []
    for role in ops.ROLES:
        choices = {}
        for sign in ("lt", "gt"):
            for batch in ((exam, spare) if mode == "fill" else (exam,)):
                options = [r for r in batch if r["signs"].get(field) == sign and r["role"] == role]
                if options:
                    choices[sign] = min(options, key=lambda q: hash_value(["exam", seed, q["id"]]))
                    break
        if len(choices) == 2:
            selected.extend(choices.values())
    return selected


def train(
    pool: list[Row], ids: list[str], exam: list[Row], truth: dict[str, str], ask: Ask,
    mode: str, seed: int,
) -> tuple[Row, Counter[str]]:
    check(len({q["id"] for q in pool + exam}) == len(pool + exam), "Teaching and exam overlap")
    probes._check(exam)
    taught = probes.learn(pool, ids, truth.__getitem__)
    lessons = [{**q, "worker": ops.WORKERS[int(hash_value(q["id"])[:4], 16) % len(ops.WORKERS)]}
               for q in taught]
    plans = ops._fit(lessons)
    taught_ids = set(ids)
    spare = [r for r in pool if r["id"] not in taught_ids]
    spare_ids = {r["id"] for r in spare}
    picked = []
    for key, plan in plans.items():
        if len(plan.operations) != 1:
            continue
        op, = plan.operations
        fixed = [q for q in exam if q.get("workflow") == key]
        extra = [q for q in spare if q.get("workflow") == key]
        picked.extend(pick(fixed, extra, op.field, mode, seed))
    selected = {q["id"] for q in picked}
    check(len(picked) == len(selected) and not selected & taught_ids, "Repeated question")
    observed = {q["id"]: ask(q["id"]) for q in picked}
    pack = {key: p.model_dump(mode="json") for key, p in plans.items()}
    rules = service_book.design(pack, lessons, picked, observed)
    cost = Counter({
        "lessons": len(lessons), "checks": len(observed), "total": len(observed) + len(lessons),
        "extra": len(selected & spare_ids), "blank": len(rules),
        "roles": sum(len(v["roles"]) for v in rules.values()),
        "proposed": sum(len(v.operations) == 1 for v in plans.values()),
    })
    return rules, cost


def choice(rules: Row, case: Row) -> str | None:
    key = case.get("workflow")
    if key not in rules or case["role"] not in rules[key]["roles"]:
        return None
    rule = rules[key]
    return rule["table"].get(case["signs"].get(rule["field"]))


def _separate(
    pool: list[Row], ids: list[str], exam: list[Row], truth: dict[str, str], ask: Ask,
    seed: int, recipients: list[Row],
) -> tuple[Row, Counter[str], Row]:
    totals: Counter[str] = Counter()
    output = {}
    rules = {}
    for role in ops.ROLES:
        subset = [q for q in pool if q.get("role") == role]
        tests = [q for q in exam if q.get("role") == role]
        offered = {q["id"] for q in subset}
        chosen = [k for k in ids if k in offered]
        rules[role], cost = train(subset, chosen, tests, truth, ask, "fill", seed)
        totals.update(cost)
    for q in recipients:
        output[q["id"]] = choice(rules.get(q.get("role"), {}), q)
    return rules, totals, output


def trial(
    cases: list[Row], truth: dict[str, str], grades: Row, held: int, seed: int,
) -> tuple[Row, Row, Row, list[Row]]:
    _, train_folds, valid, _ = crossfit(held)
    history = [_strip(q) for q in cases if q["fold"] in train_folds]
    exam = [_strip(q) for q in cases if q["fold"] == valid]
    recipients = [_strip(q) for q in cases if q["fold"] == held]
    check(len({q["id"] for q in history + exam + recipients}) == len(cases), "Overlapping inputs")
    candidates = panel_study.choose(review_panel.sequences(history, seed))
    rules, costs, predictions = {}, {}, {}
    for key, (chooser, mode) in ARMS.items():
        ids = candidates[chooser]
        if key == "own":
            rules[key], costs[key], predictions[key] = _separate(
                history, ids, exam, truth, grades.__getitem__, seed, recipients,
            )
        else:
            rules[key], costs[key] = train(
                history, ids, exam, truth, grades.__getitem__, mode, seed,
            )
            predictions[key] = {q["id"]: choice(rules[key], q) for q in recipients}
    return rules, costs, predictions, recipients
