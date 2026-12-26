"""Choose a small number of suspect observations for a separate source audit."""

from collections.abc import Callable

from benchmark.protocol import check, hash_value
from scripts.value import procedures as ops
from scripts.value.decisions import Row

METHODS = ("none", "impact", "prior", "online", "conflict", "effect",
           "random0", "random1", "random2", "random3", "random4", "all")


def _opposite(plans: Row, item: Row) -> bool:
    choice = ops._choose(plans, item)
    return choice is not None and choice != item["winner"]


def _difference(start: list[Row], batch: list[Row], pos: int, queries: list[Row]) -> Row:
    item = batch[pos]
    flow = item["workflow"]
    earlier = [r for r in start if r["workflow"] == flow]
    after = [r for r in batch if r["workflow"] == flow]
    full = ops._fit(earlier + after)
    removed = ops._fit(earlier + [r for r in after if r["id"] != item["id"]])
    changed = recovered = 0
    for q in queries:
        if q.get("workflow") != flow:
            continue
        a, b = ops._choose(full, q), ops._choose(removed, q)
        changed += a != b
        recovered += a != b and b is not None
    return {"id": item["id"], "conflict": _opposite(removed, item),
            "changes": changed, "recovered": recovered}


def _next(
    start: list[Row], batch: list[Row], queries: list[Row], seen: set[str], method: str,
) -> tuple[int, Row] | None:
    pool = [i for i, q in enumerate(batch) if q["signs"] and q["id"] not in seen]
    if not pool or method == "none":
        return None

    def detail(i: int) -> Row:
        return _difference(start, batch, i, queries)

    if method == "all":
        return pool[0], detail(pool[0])
    if method.startswith("random"):
        i = min(pool, key=lambda j: hash_value(["extra-check", method, batch[j]["id"]]))
        return i, detail(i)
    if method in ("prior", "online"):
        plans = ops._fit(start)
        for i in pool:
            if method == "online":
                key = batch[i]["workflow"]
                plans = ops._fit([r for r in start + batch[:i] if r["workflow"] == key])
            if _opposite(plans, batch[i]):
                return i, detail(i)
        return None
    ranked = []
    for i in pool:
        item = detail(i)
        if method == "effect" or item["conflict"]:
            order = (0, 0) if method == "conflict" else (-item["recovered"], -item["changes"])
            ranked.append((order, hash_value(["tie-fact", item["id"]]), i, item))
    if not ranked:
        return None
    _, _, selected, info = min(ranked)
    return selected, info


def review(
    start: list[Row], updates: list[Row], queries: list[Row], method: str,
    audit: Callable[[str], Row],
) -> tuple[list[Row], list[Row]]:
    check(method in METHODS and all("winner" not in q for q in queries),
          "Unknown method or label supplied")
    check(len({q["id"] for q in start + updates + queries}) == len(start) + len(updates)
          + len(queries), "Repeated task")
    seen, log = set(), []
    batch = list(updates)
    for _ in range(len(batch) if method == "all" else 2):
        selected = _next(start, batch, queries, seen, method)
        if selected is None:
            break
        i, info = selected
        q = batch[i]
        verified = audit(q["id"])
        check(verified.keys() <= q["signs"].keys()
              and all(v in ("lt", "gt", "eq") for v in verified.values()), "Invalid correction")
        signs = {**q["signs"], **verified}
        log.append({**info, "position": i + 1, "checked": len(verified),
                    "corrected": q["signs"] != signs})
        batch[i] = {**q, "signs": signs}
        seen.add(q["id"])
    return batch, log
