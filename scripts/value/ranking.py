"""Cross-fit numerical evidence signals, with separate calibration and recipient predictions."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value.candidates import Pool
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.team import elapsed


@dataclass(frozen=True)
class Entry:
    pool: Pool
    gold: frozenset[int]
    fold: int


Fit = Callable[[list[Entry], list[Pool]], tuple[list[list[int]], Row]]
PACKAGES = {"lightgbm": "4.6.0", "numpy": "2.3.5", "scipy": "1.16.3"}
TREES = 80
PARAMS = {
    "objective": "binary", "num_leaves": 15, "learning_rate": 0.07, "device_type": "cpu",
    "num_threads": 2, "seed": 42, "deterministic": True, "force_col_wise": True,
    "verbosity": -1, "lambda_l2": 1.0, "min_data_in_leaf": 18,
}


def learn(
    train: list[Entry], targets: list[Pool], *, scores_out: list[dict[int, int]] | None = None,
) -> tuple[list[list[int]], Row]:
    # Optional study dependencies. Replay and the application do not require them.
    for library, wanted in PACKAGES.items():
        check(import_module(library).__version__ == wanted, "Use the pinned ranker packages")
    np = import_module("numpy")
    lgb = import_module("lightgbm")
    start = perf_counter_ns()
    inputs = np.asarray([v for row in train for v in row.pool.features], dtype="float32")
    labels = [int(d in row.gold) for row in train for d in row.pool.ids]
    check(len(inputs) == len(labels) and set(labels) == {0, 1}, "Insufficient observations")
    dataset = lgb.Dataset(inputs, label=labels)
    model = lgb.train(dict(PARAMS), dataset, num_boost_round=TREES)
    train_us = elapsed(start)
    digest = hash_value(model.model_to_string())
    start = perf_counter_ns()
    inputs = np.asarray([v for pool in targets for v in pool.features], dtype="float32")
    scores = model.predict(inputs, num_threads=2)
    check(bool(np.isfinite(scores).all()), "Invalid relevance scores")
    orders = []
    offset = 0
    for pool in targets:
        size = len(pool.ids)
        pairs = zip(pool.ids, scores[offset:offset + size], strict=True)
        ranked = sorted(pairs, key=lambda pair: (-pair[1], pair[0]))
        if scores_out is not None:
            scores_out.append({idx: int(float(score) * 1000) for idx, score in ranked})
        orders.append([d for d, _ in ranked[:10]])
        offset += size
    check(offset == len(scores), "Missing predictions")
    return orders, {
        "artifact": digest, "training_us": train_us, "prediction_us": elapsed(start),
        "samples": len(labels), "relevant": sum(labels), "candidates_scored": offset,
    }


def _ranks(row: Entry, ranked: list[int]) -> list[int]:
    check(len(set(ranked)) == len(ranked) <= 10 and set(ranked) <= set(row.pool.ids),
          "Invalid returned documents")
    return [p for p, doc in enumerate(ranked, 1) if doc in row.gold]


def fit_folds(items: list[Entry], fit: Fit = learn) -> tuple[list[Row], list[Row]]:
    rows: list[Row] = [
        {"fold": r.fold, "needed": len(r.gold), "available": len(r.gold.intersection(r.pool.ids)),
         "positions": {name: _ranks(r, ids) for name, ids in r.pool.order.items()}}
        for r in items
    ]
    reports = []
    for i in range(FOLDS):
        single, team, valid, held = crossfit(i)
        for arm, train_folds, targets in (
            ("personal", (single,), (held,)), ("team", team, (held, valid)),
        ):
            train = [r for r in items if r.fold in train_folds]
            indices = [index for index, r in enumerate(items) if r.fold in targets]
            check(bool(train) and bool(indices) and not set(train_folds).intersection(targets),
                  "Invalid participant assignment")
            output, audit = fit(train, [items[index].pool for index in indices])
            for idx, ranking in zip(indices, output, strict=True):
                positions = _ranks(items[idx], ranking)
                if items[idx].fold == held:
                    rows[idx]["positions"][arm] = positions
                else:
                    check(arm == "team" and items[idx].fold == valid, "Wrong calibration model")
                    rows[idx]["calibration_team"] = positions
            reports.append({"held": i, "arm": arm, "train_folds": list(train_folds),
                            "predict_folds": list(targets), "examples": len(train),
                            "predicted": len(indices), **audit})
    return rows, reports
