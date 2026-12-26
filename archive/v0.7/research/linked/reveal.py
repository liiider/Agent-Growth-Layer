"""Independent scoring entry point, only after the complete output seal."""

from collections import Counter

from research.handoff import desk, shop

from . import custodian, judge, run
from . import pipeline as p
from .study import AUTHOR, CALLS, POLICY, RUN, Row, digest, read, require, verify, write


def costs(rows: list[Row]) -> Row:
    total: Counter[str] = Counter()
    for row in rows:
        u = row["usage"]
        total.update(calls=1, input=u["input_tokens"], output=u["output_tokens"],
                     cache=u["cached_input_tokens"], elapsed_ns=row["ns"],
                     clipped=row["finish"] == "length")
    return dict(total)


def summary(records: list[Row]) -> Row:
    counts: Counter[str] = Counter()
    splits = {}
    for column in ("topic", "role", "kind", "version", "changed", "exception"):
        split = {}
        for v in sorted({r[column] for r in records}):
            part = [r for r in records if r[column] == v]
            split[str(v)] = [sum(r["ok"] for r in part), len(part)]
        splits[column] = split
    for r in records:
        counts.update(r["missed"])
    return dict(correct=sum(r["ok"] for r in records), severe=sum(r["severe"] for r in records),
                field_errors=dict(counts), splits=splits,
                reasons=dict(Counter(r["reason"] for r in records)))


def existing_checks() -> Row:
    leaked, blocked = [], []
    for q in shop.orders():
        old = shop.expected(q, 1)
        allow = desk.binding(q, 2, old)
        if allow and old != shop.expected(q, 2):
            leaked.append(q["id"])
        if not allow and old == shop.expected(q, 2):
            blocked.append(q["id"])
    return dict(leaked=leaked, blocked=blocked)


def evaluate(batch: list[Row], remote: bool) -> Row:
    cards, truth = read(p.CARDS), read(custodian.TRUTH)
    filters = {t: judge.filtering(cards[t], truth) for t in ("accepted", "votes")}
    inputs = {q["id"]: q for q in read(AUTHOR/"visible.json")}
    gold = read(custodian.GOLD)
    arms = p.ARMS if remote else p.ARMS.replace("D", "")
    details: dict[str, list[Row]] = {arm: [] for arm in arms}
    totals = {}
    summaries = {}
    for arm in arms:
        records = details[arm]
        calls = []
        for job in sorted((j for j in batch if j["arm"] == arm),
                          key=lambda j: (j["id"], j["version"])):
            name, v = job["id"], job["version"]
            item = read(CALLS/(job["key"]+".json"))
            require(p.matches(job, item), "Response does not match job")
            calls.append(item)
            q, ref = inputs[name], gold[name]
            result = judge.mark(q, ref["labels"], item["answer"], v)
            require(ref["decision"][v-1] == result["expected"], "Gold drift")
            records.append(dict(**result, id=name, version=v, topic=q["topic"], role=q["role"],
                                prompt=job["prompt"], example=job["example"], kind=ref["kind"],
                                changed=ref["decision"][0] != ref["decision"][1],
                                exception=ref["exception"][v-1] or result["expected"] == "C3@2"))
        totals[arm] = costs(calls)
        summaries[arm] = summary(records)
    first = p.initial()
    drafts = [read(CALLS/(j["key"]+".json")) for j in first[:2]]
    strong = [read(POLICY/f"writer-{i}.json") for i in (1, 2)]
    totals["write"] = costs(drafts)
    totals["calibrate"] = costs([read(CALLS/(j["key"]+".json")) for j in first[2:]])
    same = [a["prompt"] == b["prompt"] for a, b in zip(details["G"], details["C"], strict=True)]
    exposure = {a: sum(bool(r["example"]) for r in details[a]) for a in "GC"}
    exposure["same"] = sum(same)
    exposure["same_disagreements"] = sum(
        identity and a["ok"] != b["ok"]
        for identity, a, b in zip(same, details["G"], details["C"], strict=True))
    return dict(
        totals=totals, summaries=summaries, exposure=exposure, filter=filters,
        decisions=judge.verdict(details, filters["accepted"]["passed"]),
        table={"local": judge.writer([r["answer"] for r in drafts]),
               "archived": judge.writer([r["answer"] for r in strong]),
               "binding": existing_checks()}, details=details,
        price=None, sealed=digest(run.SEALED_OUTPUTS),
    )


def main() -> None:
    outputs = read(run.SEALED_OUTPUTS)
    run.verify_inputs()
    p.gate(p.READY, outputs["ready"])
    verify(outputs["sha256"])
    verify(outputs["retries"])
    batch = run.terminal()
    require(len(outputs["sha256"]) == (322 if outputs["remote"] else 272), "Incomplete seal")
    require(not (RUN/"reveal.json").exists(), "Study already revealed")
    report = evaluate(batch, outputs["remote"])
    write(RUN/"reveal.json", report)
    print("Scored and sealed", digest(RUN/"reveal.json"), report["decisions"]["decision"])


if __name__ == "__main__":
    main()
