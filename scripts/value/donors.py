"""Hold task and label counts fixed while retaining corrections by contributor role."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import review_queue, role_study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, _paired, crossfit, score_rows
from scripts.value.queue_study import inputs
from scripts.value.ranking import Entry, Fit, _ranks, learn
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

Masks = dict[str, frozenset[int]]


def restore(past: list[Entry], field: str, logs: list[Row]) -> dict[int, int]:
    offers = []
    for log in logs:
        index = log["i"]
        check(0 <= index < len(past), "Missing original task")
        matches = [d for d in past[index].pool.ids if hash_value([index, d]) == log["choice"]]
        check(len(matches) == 1, "Missing candidate")
        offers.append(review_queue.Offer(index, matches[0], log["priority"]))
    accepted, original = review_queue.evaluate(past, field, offers)
    check(original == logs, "Changed review")
    return accepted


def revisions(titles: list[str], roles: list[str], accepted: set[int]) -> Masks:
    selected = frozenset(accepted)
    masks = {"base": frozenset(), "all": selected}
    for title in titles:
        subset = frozenset(i for i in selected if roles[i] == title)
        masks["only/" + title] = subset
        masks["others/" + title] = selected - subset
    return masks


def rerank(
    observed: review_queue.History, accepted: dict[int, int], masks: Masks,
    targets: list[Entry], fit: Fit = learn,
) -> list[Row]:
    reused: dict[frozenset[int], list[list[int]]] = {}
    positions: list[Row] = [{} for _ in targets]
    check(accepted.keys() <= observed.keys(), "Unconfirmed history")
    for name, chosen in masks.items():
        if chosen not in reused:
            train = [replace(r, gold=frozenset([accepted[i]])) if i in chosen else r
                     for i, r in observed.items()]
            orders, _ = fit(train, [r.pool for r in targets])
            reused[chosen] = [_ranks(r, order) for r, order in zip(targets, orders, strict=True)]
        for row, ranks in zip(positions, reused[chosen], strict=True):
            row[name] = ranks
    return positions


def cross(rows: list[Row], labels: list[str]) -> Row:
    """Recipient first, contributor second. Compare substitutions in both directions."""
    check(len(rows) == len(labels) > 0, "Missing role")
    titles = sorted(set(labels))
    methods = set(revisions(titles, [], set()))
    check(all(set(r["positions"]) == methods for r in rows), "Missing intervention")
    for name in sorted(methods):
        score_rows(rows, name)
    impact = {}
    for target in titles:
        cases = [r for r, label in zip(rows, labels, strict=True) if label == target]
        impact[target] = {
            role: {"alone": _paired(cases, "base", "only/" + role),
                   "added": _paired(cases, "others/" + role, "all"),
                   "without": _paired(cases, "base", "others/" + role),
                   "to_own": _paired(cases, "only/" + role, "all")}
            for role in titles
        }
    return impact


def capture(root: Path, name: str, labels: list[str], controls: list[Row], prior: Row) -> Row:
    items = load_inputs(root, name, json.loads(BASELINE.read_bytes())["datasets"][name])
    ranks: list[Row] = [{} for _ in items]
    sizes = []
    for held in range(FOLDS):
        _, workers, _, _ = crossfit(held)
        field = controls[held]["fixed"]
        history = [r for r in items if r.fold in workers]
        source = [label for label, r in zip(labels, items, strict=True) if r.fold in workers]
        test = [i for i, r in enumerate(items) if r.fold == held]
        accepted = restore(history, field, prior["log"][held]["groups"]["shown"])
        methods = revisions(sorted(set(labels)), source, set(accepted))
        sizes.append({k: len(v) for k, v in methods.items()})
        observed = review_queue.reviewable(history, field)
        positions = rerank(observed, accepted, methods, [items[i] for i in test])
        for i, record in zip(test, positions, strict=True):
            ranks[i] = record
    return {"sizes": sizes, "positions": ranks}


def recount(sample: Row, labels: list[str], source: list[Row], review: Row) -> Row:
    rows = []
    check(len(source) == len(labels) == len(sample["positions"])
          and len(sample["sizes"]) == FOLDS, "Missing assignments")
    for held, sizes in enumerate(sample["sizes"]):
        _, workers, _, _ = crossfit(held)
        past = [label for label, row in zip(labels, source, strict=True) if row["fold"] in workers]
        accepted = {d["i"] for d in review["log"][held]["groups"]["shown"] if d["accepted"]}
        methods = revisions(sorted(set(labels)), past, accepted)
        check(sizes == {k: len(v) for k, v in methods.items()}, "Wrong number of replacements")
        for i, row in enumerate(source):
            if row["fold"] != held:
                continue
            reused: dict[frozenset[int], list[int]] = {}
            observed = sample["positions"][i]
            for name, mask in methods.items():
                check(reused.setdefault(mask, observed[name]) == observed[name],
                      "Identical feedback with different positions")
    for r, current, old in zip(source, sample["positions"], review["positions"], strict=True):
        check(current["base"] == old["visible"] and current["all"] == old["shown"],
              "Different original cohort")
        rows.append({**r, "positions": current})
    return cross(rows, labels)


def replay(data: Row, original: Row, prior: Row, roles: Row) -> Row:
    check(data["protocol"] == "retain-by-role-1" and data["roles"] == hash_value(roles)
          and set(data["studies"]) == set(FILES) and roles["review"] == hash_value(prior)
          and roles["ranking"] == hash_value(original), "Different inputs")
    return {k: recount(data["studies"][k], roles["studies"][k]["roles"],
                       original["studies"][k]["rows"], prior["studies"][k]) for k in FILES}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original, prior = inputs()
    roles = json.loads((RESULTS / "roles.json").read_bytes())
    check(roles["summary"] == role_study.replay(roles, original, prior), "Changed roles")
    if args.replay:
        data = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        studies = {}
        for name in FILES:
            labels = roles["studies"][name]["roles"]
            studies[name] = capture(args.root, name, labels, original["summary"][name]["selection"],
                                    prior["studies"][name])
            save(folder / f"{name}.json", studies[name])
            print(name, "complete", flush=True)
        data = {"protocol": "retain-by-role-1", "roles": hash_value(roles), "studies": studies}
        data["summary"] = replay(data, original, prior, roles)
        save(folder / "donors.json", data)
    result = replay(data, original, prior, roles)
    check(result == data["summary"], "Inconsistent marginal changes")
    print(sum(len(v) for v in result.values()), "roles checked")


if __name__ == "__main__":
    main()
