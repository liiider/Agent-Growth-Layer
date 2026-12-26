"""Fold assignment and offline scoring. No training libraries or source text needed."""

from collections.abc import Iterable
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value.candidates import FIXED
from scripts.value.decisions import Row

POLICIES = (*FIXED, "personal", "team")
FOLDS = 5


def fold_map(groups: Iterable[str]) -> dict[str, int]:
    ordered = sorted(set(groups), key=lambda g: hash_value(["public-transfer-v1", g]))
    check(len(ordered) >= FOLDS, "Insufficient independent groups")
    return {group: i % FOLDS for i, group in enumerate(ordered)}


def crossfit(held: int) -> tuple[int, tuple[int, ...], int, int]:
    check(type(held) is int and 0 <= held < FOLDS, "Invalid fold")
    others = tuple((held + gap) % FOLDS for gap in (2, 3, 4))
    return others[0], others, (held + 1) % FOLDS, held


def score_rows(rows: list[Row], arm: str) -> Row:
    check(bool(rows), "Empty evaluation")
    for row in rows:
        ranks = row["positions"][arm]
        check(all(type(r) is int and 1 <= r <= 10 for r in ranks)
              and sorted(set(ranks)) == ranks and type(row["needed"]) is int
              and type(row["available"]) is int and row["needed"] > 0
              and len(ranks) <= row["available"] <= row["needed"], "Invalid evidence ranks")
    results: Row = {}
    for k in (5, 10):
        hits = [sum(position <= k for position in r["positions"][arm]) for r in rows]
        rates = [n / r["needed"] for n, r in zip(hits, rows, strict=True)]
        results[f"recall{k}"] = fmean(rates)
        results[f"all{k}"] = sum(f == 1 for f in rates) / len(rows)
    return results


def qualification(scores: Row) -> bool:
    team, fixed = scores["team"], scores["fixed"]
    return (
        team["all5"] >= scores["raw"]["all5"] + 0.10 - 1e-12
        and team["all5"] >= fixed["all5"] + 0.05 - 1e-12
        and team["all5"] >= scores["personal"]["all5"] + 0.02 - 1e-12
        and team["recall5"] >= fixed["recall5"]
    )


def _best(scores: Row) -> str:
    def preferences(arm: str) -> tuple[float, ...]:
        return tuple(scores[arm][k] for k in ("all5", "recall5", "all10"))
    return max(FIXED, key=preferences)


def _selection(rows: list[Row], held: int) -> Row:
    _, _, calibration, _ = crossfit(held)
    # These predictions come from the SAME training folds as the assessed model.
    # Its calibration fold's own evaluation model could have trained on the held fold.
    valid = [{**r, "positions": {**r["positions"], "team": r["calibration_team"]}}
             for r in rows if r["fold"] == calibration]
    scores = {policy: score_rows(valid, policy) for policy in POLICIES}
    baseline = _best(scores)
    fixed, team = scores[baseline], scores["team"]
    use = team["all5"] >= fixed["all5"] + 0.03 - 1e-12 and team["recall5"] >= fixed["recall5"]
    return {"assessment": held, "calibration": calibration, "fixed": baseline,
            "published": "team" if use else baseline}


def _paired(rows: list[Row], before: str, after: str) -> dict[str, int]:
    gained = lost = 0
    for row in rows:
        def complete(key: str, item: Row = row) -> bool:
            return sum(rank <= 5 for rank in item["positions"][key]) == item["needed"]
        old, new = complete(before), complete(after)
        gained += new and not old
        lost += old and not new
    return {"gained": gained, "lost": lost, "net": gained - lost}


def combine(rows: list[Row]) -> Row:
    check({r["fold"] for r in rows} == set(range(FOLDS))
          and all(type(r["fold"]) is int and set(r["positions"]) == set(POLICIES)
                  for r in rows), "Missing fold or policy")
    plans = [_selection(rows, i) for i in range(FOLDS)]
    augmented = []
    for row in rows:
        plan = plans[row["fold"]]
        ranks = row["positions"]
        assigned = {name: ranks[plan[name]] for name in ("fixed", "published")}
        augmented.append({**row, "positions": {**ranks, **assigned}})
    scores = {k: score_rows(augmented, k) for k in (*POLICIES, "fixed", "published")}
    return {
        "scored": len(rows), "arms": scores, "selection": plans,
        "best_fixed_posthoc": _best(scores),
        "approved_folds": sum(p["published"] == "team" for p in plans),
        "strong": qualification(scores), "five_beats_ten": scores["team"]["all5"]
        >= scores["raw"]["all10"],
        "all_available": sum(r["available"] == r["needed"] for r in rows) / len(rows),
        "team_vs_fixed": _paired(augmented, "fixed", "team"),
        "team_vs_personal": _paired(augmented, "personal", "team"),
        "published_vs_fixed": _paired(augmented, "fixed", "published"),
    }
