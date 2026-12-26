"""Controls for label dependence, shared evidence, learning curves and source shift."""

from collections import defaultdict
from dataclasses import replace

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.ranking import Entry, Fit, fit_folds, learn

BUDGETS = (5, 20, 50, 100, 200)


def title_folds(titles: list[set[str]]) -> tuple[list[int], Row]:
    """Union requests connected by any shared supporting title. No headings reach the scorer."""
    parents = list(range(len(titles)))

    def root(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    seen: dict[str, int] = {}
    for i, names in enumerate(titles):
        check(bool(names), "Missing reference title")
        for text in sorted(names):
            peer = root(seen.setdefault(text, i))
            current = root(i)
            parents[max(peer, current)] = min(peer, current)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(titles)):
        groups[root(i)].append(i)
    check(len(groups) >= FOLDS, "Too few independent title components")
    counts, splits = [0] * FOLDS, [-1] * len(titles)
    for group in sorted(groups.values(), key=lambda g: (-len(g), hash_value(g))):
        fold = min(range(FOLDS), key=counts.__getitem__)
        counts[fold] += len(group)
        for index in group:
            splits[index] = fold
    check(all(splits[i] == splits[seen[t]] for i, group in enumerate(titles) for t in group),
          "A title crosses folds")
    return splits, {"groups": len(groups), "largest": max(map(len, groups.values())),
                    "counts": counts}


def corrupt(items: list[Entry]) -> list[Entry]:
    """Put the same number of positive labels on arbitrary candidates in each training row."""
    result = []
    for i, item in enumerate(items):
        total = len(item.gold.intersection(item.pool.ids))
        ids = sorted(item.pool.ids, key=lambda v: hash_value(["placebo", i, v]))
        result.append(replace(item, gold=frozenset(ids[:total])))
    return result


def assignments(items: list[Entry], held: int) -> dict[str, list[Entry]]:
    _, team, _, _ = crossfit(held)
    indices = sorted((i for i, r in enumerate(items) if r.fold in team),
                     key=lambda i: hash_value(["curve", i]))
    ordered = [items[i] for i in indices]
    return {
        "permuted": corrupt([r for r in items if r.fold in team]),
        "worker_b": [r for r in items if r.fold == team[1]],
        "worker_c": [r for r in items if r.fold == team[2]],
        **{f"n{n}": ordered[:n] for n in BUDGETS},
    }


def diagnostics(
    items: list[Entry], outside: list[Entry], strict: list[int] | None, *, fit: Fit = learn,
) -> tuple[list[Row], dict[str, list[int]]]:
    rows: list[Row] = [{} for _ in items]
    sizes: dict[str, list[int]] = defaultdict(list)

    def apply(arm: str, training: list[Entry], targets: list[int]) -> None:
        predictions, _ = fit(training, [items[i].pool for i in targets])
        sizes[arm].append(len(training))
        for i, ids in zip(targets, predictions, strict=True):
            check(len(set(ids)) == len(ids) <= 10 and set(ids) <= set(items[i].pool.ids)
                  and arm not in rows[i], "Invalid model output")
            rows[i][arm] = [j for j, idx in enumerate(ids, 1) if idx in items[i].gold]

    for held in range(FOLDS):
        targets = [i for i, row in enumerate(items) if row.fold == held]
        for name, history in assignments(items, held).items():
            apply(name, history, targets)
        if strict is not None:
            _, train, _, _ = crossfit(held)
            apply("disjoint", [r for r, label in zip(items, strict, strict=True) if label in train],
                  [i for i, label in enumerate(strict) if label == held])
    apply("cross", outside, list(range(len(items))))
    return rows, dict(sizes)


def reproduce(
    items: list[Entry], recorded: Row, *,
    scores: dict[tuple[int, int], dict[int, int]] | None = None,
) -> list[dict[str, list[int]]]:
    """Restore predicted order for the short answers and compare all original predictions."""
    rankings = [{"R": entry.pool.order["raw"]} for entry in items]
    calls = 0

    def track(training, targets):
        nonlocal calls
        held, arm = divmod(calls, 2)
        outputs = [] if arm and scores is not None else None
        predictions, audit = learn(training, targets, scores_out=outputs)
        calls += 1
        _, _, valid, _ = crossfit(held)
        selected = [i for i, row in enumerate(items)
                    if row.fold == held or (arm and row.fold == valid)]
        if scores is not None and outputs is not None:
            for index, values in zip(selected, outputs, strict=True):
                scores[held, index] = values
        for idx, pool, ids in zip(selected, targets, predictions, strict=True):
            check(items[idx].pool is pool, "Wrong paired input")
            if items[idx].fold == held:
                rankings[idx]["T" if arm else "P"] = ids
        return predictions, audit

    positions, models = fit_folds(items, track)
    check(positions == recorded["rows"], "Reproduced ranks differ")
    for run, old in zip(models, recorded["models"], strict=True):
        check(all(v == old[k] for k, v in run.items() if not k.endswith("_us")),
              "Reproduced model differs")
    return rankings


def rescore(original: Row, control: Row) -> Row:
    cases = original["rows"]
    expected = {"permuted", "worker_b", "worker_c", "cross", *(f"n{n}" for n in BUDGETS)}
    if control["titles"] is not None:
        expected.add("disjoint")
        check(sum(control["titles"]["counts"]) == len(cases), "Missing title groups")
    check(expected == set(control["sizes"]), "Incomplete diagnostics")
    for key, sizes in control["sizes"].items():
        check(len(sizes) == (1 if key == "cross" else 5) and min(sizes) > 0, "Missing folds")
    rows = []
    for first, added in zip(cases, control["positions"], strict=True):
        check(set(added) == expected, "Missing control")
        rows.append({**first, "positions": {**first["positions"], **added}})
    scores = {arm: score_rows(rows, arm) for arm in sorted(expected | {"personal", "team"})}
    scores["mean_personal"] = {
        key: sum(scores[a][key] for a in ("personal", "worker_b", "worker_c")) / 3
        for key in scores["personal"]
    }
    return scores
