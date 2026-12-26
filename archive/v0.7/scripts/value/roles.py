"""Separate histories by task family and validate cross-role pooling off the test fold."""

import re
from collections import Counter
from statistics import fmean

from benchmark.protocol import check
from scripts.value.decisions import Row
from scripts.value.evidence import _paired, crossfit, score_rows
from scripts.value.ranking import Entry, Fit, _ranks, learn
from scripts.value.review_queue import reviewable

HISTORIES = ("full", "visible")
COMPARE = {"pool": "own", "scoped": "own", "other": "fixed"}


def role_name(source: str, category: str) -> str:
    if source == "musique":
        check(category.startswith(("2hop", "3hop", "4hop")), "Unrecognized MuSiQue type")
        return category[:4]
    return category


def fit_round(
    entries: list[Entry], roles: list[str], mode: str, field: str, held: int, fit: Fit = learn,
) -> Row:
    check(mode in HISTORIES and len(roles) == len(entries), "Expected assigned roles")
    _, workers, cal, _ = crossfit(held)
    past = [i for i, r in enumerate(entries) if r.fold in workers]
    training = {i: entries[i] for i in past}
    if mode == "visible":
        visible = reviewable(list(training.values()), field)
        training = {past[i]: r for i, r in visible.items()}
    indices = [i for i, r in enumerate(entries) if r.fold in (held, cal)]
    positions: dict[int, Row] = {i: {} for i in indices}
    models = {}

    def predict(key: str, inputs: list[Entry], tasks: list[int], role: str = "") -> None:
        targets = [entries[i] for i in tasks]
        classes = {d in r.gold for r in inputs for d in r.pool.ids}
        artifact = None
        if len(classes) == 2 and targets:
            rankings, report = fit(inputs, [r.pool for r in targets])
            artifact = report["artifact"]
        else:
            rankings = [r.pool.order[field] for r in targets]
        models[key + "/" + role] = {"rows": len(inputs), "artifact": artifact}
        for i, order in zip(tasks, rankings, strict=True):
            positions[i][key] = _ranks(entries[i], order)

    predict("pool", list(training.values()), indices)
    for role in sorted(set(roles)):
        tasks = [i for i in indices if roles[i] == role]
        predict("own", [r for i, r in training.items() if roles[i] == role], tasks, role)
        predict("other", [r for i, r in training.items() if roles[i] != role], tasks, role)
    return {"counts": dict(Counter(roles[i] for i in training)), "models": models,
            "evaluation": [p for i, p in positions.items() if entries[i].fold == held],
            "calibration": [p for i, p in positions.items() if entries[i].fold == cal]}


def consider(rows: list[Row]) -> bool:
    if len(rows) < 15:
        return False
    old, new = score_rows(rows, "own"), score_rows(rows, "pool")
    changes = _paired(rows, "own", "pool")
    return (new["all5"] + 1e-12 >= old["all5"] + .03
            and new["recall5"] >= old["recall5"]
            and changes["gained"] >= 2 * changes["lost"])


def _worst(key: str, groups: list[Row]) -> float:
    return min(r[key]["all5"] - r[COMPARE[key]]["all5"] for r in groups)


def classify(all_rows: Row, groups: list[Row]) -> Row:
    gates = {}
    for method, base in COMPARE.items():
        result, old = all_rows[method], all_rows[base]
        cutoff = .02 if method == "scoped" else .03
        gates[method] = (result["all5"] + 1e-12 >= old["all5"] + cutoff
                         and result["recall5"] >= old["recall5"]
                         and _worst(method, groups) >= -.02 - 1e-12
                         and (method != "scoped" or result["gained"] >= 2 * result["lost"]))
    return gates


def conclusions(studies: Row) -> Row:
    return {k: (sum(all(s[m]["gates"][k] for m in HISTORIES) for s in studies.values()) >= 3
                and all(s[m]["worst"][k] >= -.02 - 1e-12
                        for s in studies.values() for m in HISTORIES)) for k in COMPARE}


def _validate_models(log: Row, counts: Counter[str], titles: list[str]) -> None:
    check(log["counts"] == dict(counts), "Changed training assignments")
    expected = {"pool/": sum(counts.values())}
    for name in titles:
        expected["own/" + name] = counts[name]
        expected["other/" + name] = expected["pool/"] - counts[name]
    check(log["models"].keys() == expected.keys(), "Missing role model")
    for key, item in log["models"].items():
        digest = item["artifact"]
        check(item["rows"] == expected[key] and (digest is None or (
            item["rows"] > 0 and bool(re.fullmatch("[a-f0-9]{64}", digest))
        )), "Wrong model or training size")


def review_roles(roles: list[str], rows: list[Row], review: Row) -> Row:
    """Attribute original reviews and later retrieval changes separately."""
    check(len(roles) == len(rows) == len(review["positions"]), "Inconsistent role list")
    offers: dict[str, list[tuple[int, bool]]] = {k: [] for k in sorted(set(roles))}
    for held, record in enumerate(review["log"]):
        _, workers, _, _ = crossfit(held)
        original = [i for i, r in enumerate(rows) if r["fold"] in workers]
        for item in record["groups"]["shown"]:
            i = original[item["i"]]
            offers[roles[i]].append((i, item["accepted"]))
    result = {}
    for role, tasks in offers.items():
        cases = [{**r, "positions": p} for k, r, p in zip(roles, rows, review["positions"],
                                                          strict=True) if k == role]
        result[role] = {
            "reviews": len(tasks), "verified": sum(ok for _, ok in tasks),
            "distinct": len({i for i, _ in tasks}), "useful": len({i for i, ok in tasks if ok}),
            "n": len(cases), **_paired(cases, "visible", "shown"),
            "before": score_rows(cases, "visible")["all5"],
            "after": score_rows(cases, "shown")["all5"],
        }
    return result


def _scores(rows: list[Row]) -> Row:
    result = {k: score_rows(rows, k) for k in ("own", "fixed", *COMPARE)}
    for method, base in COMPARE.items():
        result[method].update(_paired(rows, base, method))
    return {**result, "n": len(rows)}


def measure(
    roles: list[str], logs: list[Row], mode: str, rows: list[Row], plans: list[Row],
    old_visible: list[Row],
) -> Row:
    titles = sorted(set(roles))
    combined = []
    adoptions = Counter()
    check(len(roles) == len(rows) == len(old_visible) and mode in HISTORIES, "Missing roles")
    for held, (log, plan) in enumerate(zip(logs, plans, strict=True)):
        field = plan["fixed"]
        _, workers, cal, _ = crossfit(held)
        counts = Counter(roles[i] for i, row in enumerate(rows) if row["fold"] in workers
                         and (mode == "full" or any(p <= 5 for p in row["positions"][field])))
        _validate_models(log, counts, titles)
        selected: set[str] = set()
        for key, fold in (("calibration", cal), ("evaluation", held)):
            items = []
            indices = [i for i, row in enumerate(rows) if row["fold"] == fold]
            for i, ranks in zip(indices, log[key], strict=True):
                row, role = rows[i], roles[i]
                check(set(ranks) == {"pool", "other", "own"}, "Missing role order")
                if mode == "full" or key == "evaluation":
                    expected = (old_visible[i]["visible"] if mode == "visible"
                                else row["calibration_team"] if key == "calibration"
                                else row["positions"]["team"])
                    check(ranks["pool"] == expected, "Different shared ranking")
                fixed = row["positions"][field]
                for arm, group in (("pool", ""), ("other", role), ("own", role)):
                    if log["models"][arm + "/" + group]["artifact"] is None:
                        check(ranks[arm] == fixed, "Invalid fallback")
                active = ranks["pool" if role in selected else "own"]
                positions = {**ranks, "fixed": fixed, "scoped": active}
                items.append({**row, "role": role, "positions": positions})
            if key == "calibration":
                for method in ("pool", "other", "own"):
                    score_rows(items, method)
                selected = {r for r in titles if consider([v for v in items if v["role"] == r])}
                adoptions.update(selected)
            else:
                combined.extend(items)
    check(len(combined) == len(rows), "Missing recipient fold")
    summary = _scores(combined)
    groups: dict[str, Row] = {
        k: {**_scores([r for r in combined if r["role"] == k]), "adoptions": adoptions[k]}
        for k in titles
    }
    equal = {k: fmean(s[k]["all5"] for s in groups.values()) for k in ("own", "fixed", *COMPARE)}
    return {"all": summary, "roles": groups, "equal": equal,
            "gates": classify(summary, list(groups.values())),
            "worst": {k: _worst(k, list(groups.values())) for k in COMPARE}}
