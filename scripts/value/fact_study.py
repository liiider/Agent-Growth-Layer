"""Separate verification of an upstream read from a challenge to historical policy."""

import argparse
import json
from pathlib import Path

from benchmark.datasets import FILES, batches, verify
from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, answers, fact_queue, fact_reader, procedure_scores
from scripts.value import compare_passages as cp
from scripts.value import procedures as ops
from scripts.value.candidates import retrieve
from scripts.value.decisions import Row
from scripts.value.learning_curve import pair
from scripts.value.procedure_inputs import TRIALS, WIKI, controls
from scripts.value.revision_study import lessons
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE

PROTOCOL = "fact-check-1"
NAMES = ("next", "next_m")


def _patch(q: Row, question: str, passages: list[str]) -> Row:
    pair = cp.extract(question, passages)
    if not pair:
        check("workflow" not in q, "Incorrect pair")
        return {}
    check(pair.signs == q["signs"] and q["workflow"] == pair.workflow
          and pair.role == q["role"], "Changed input reading")
    alts = fact_reader.alternatives(question, passages)
    return alts if any(v["signs"] != pair.signs for v in alts.values()) else {}


def inputs(root: Path, sources: dict[str, Path], prior: Row) -> Row:
    baseline = json.loads(BASELINE.read_bytes())["datasets"][WIKI]
    check(verify(root, WIKI) == baseline["sha256"], "Unexpected corpus")
    (docs, records), = batches(root, WIKI)
    queries = {answer_sources.identity(WIKI, r.id): r.question for r in records if not r.skip}
    old = prior["history"]
    questions = [queries[q["id"]] for q in old]
    history = {}
    for q, query, pool in zip(old, questions, retrieve(WIKI, docs, questions), strict=True):
        shown = [answer_sources.excerpt(query, docs[j], article=True)[0]
                 for j in pool.order["linked"][:5]]
        if patch := _patch(q, query, shown):
            history[q["id"]] = patch
    allowed = {q["id"] for q in prior["trials"]["main"]}
    check(all(q["id"] not in allowed for q in prior["trials"]["next"]), "Leaked outcomes")
    evidence = {key: r["evidences"] for r in json.loads((root / FILES[WIKI][0]).read_bytes())
                if (key := answer_sources.identity(WIKI, r["_id"])) in allowed}
    groups = {}
    studies = controls()
    for name in NAMES:
        checks = {}
        record = {}
        for key, trial in (("first", name.replace("next", "main")), ("second", name)):
            _, stage, arm, _ = TRIALS[trial]
            items = answers.verified(sources[stage] / f"{WIKI}-inputs.json",
                                     studies[stage][WIKI]["inputs"])
            changes = {}
            for item, task in zip(items, prior["trials"][trial], strict=True):
                check(item["id"] == task["id"], "Changed question")
                query, shown = item["question"], item["passages"][arm]
                if patch := _patch(task, query, shown):
                    changes[task["id"]] = patch
                if key == "first" and task.get("signs"):
                    pair_read = cp.extract(query, shown)
                    assert pair_read
                    checks[task["id"]] = fact_reader.confirm(
                        pair_read.options, task["role"], task["signs"], evidence[task["id"]],
                    )
            record[key] = changes
        groups[name] = {**record, "checks": checks}
    return {"history": history, "groups": groups}


def adapt(tasks: list[Row], patches: Row, mode: str) -> list[Row]:
    check(patches.keys() <= {r["id"] for r in tasks if "workflow" in r}, "Wrong source")
    result = []
    for q in tasks:
        if q["id"] not in patches:
            result.append(q)
            continue
        update = patches[q["id"]][mode]
        check(update.keys() == {"signs", "expert"} and update["signs"].keys() <= set(ops.FIELDS)
              and set(update["signs"].values()) <= {"lt", "gt", "eq"}
              and update["expert"] in (None, *ops.SIDES), "Unexpected comparison")
        result.append({**q, **update} if "expert" in q else {**q, "signs": update["signs"]})
    return result


def choices(
    history: list[Row], extra: list[Row], tasks: list[Row], historical: Row, sample: Row,
) -> Row:
    checks = sample["checks"]
    check(checks.keys() == {q["id"] for q in extra if q["signs"]}, "Unexpected fact check")
    log, predictions = {}, {}
    for method in fact_queue.METHODS:
        observations, log[method] = fact_queue.review(
            history, extra, tasks, method, checks.__getitem__,
        )
        plans = ops._fit(history + observations)
        predictions[method] = [ops._choose(plans, q) for q in tasks]
    predictions["count"] = ops._loose(history + extra, tasks)
    predictions["expert"] = [q.get("expert") for q in tasks]
    for mode in fact_reader.MODES:
        revised = adapt(history, historical, mode) + adapt(extra, sample["first"], mode)
        pending = adapt(tasks, sample["second"], mode)
        plans = ops._fit(revised)
        predictions[mode] = [ops._choose(plans, q) for q in pending]
        predictions[mode + "_expert"] = [q.get("expert") for q in pending]
    return {"choices": predictions, "log": log}


def propose(data: Row, prior: Row, grades: Row) -> Row:
    history = [r for r in prior["history"] if r.get("workflow")]
    results = {}
    for name in NAMES:
        source = name.replace("next", "main")
        first = lessons(prior["trials"][source], grades["scores"][source])
        results[name] = choices(history, first, prior["trials"][name], data["history"],
                                data["groups"][name])
    return results


def locked(record: Row, prior: Row, grades: Row) -> Row:
    check(record["protocol"] == PROTOCOL and record["original"] == hash_value([prior, grades]),
          "Changed historical evidence")
    plans = propose(record["inputs"], prior, grades)
    check(record["seal"] == hash_value(plans), "Changed verification order or decision")
    return plans


def replay(record: Row, prior: Row, grades: Row, runs: Row) -> Row:
    plans = locked(record, prior, grades)
    studies = {}
    for name, group in plans.items():
        source, _, arm, size = TRIALS[name]
        calls = [r for r in runs["rows"] if r["arm"] == arm]
        check(len(calls) == size and runs["source"] == source, "Wrong recipients")
        marks, tasks = grades["scores"][name], prior["trials"][name]
        stats, exact, checks = {}, {}, {}
        for method, decisions in group["choices"].items():
            scores = procedure_scores.measure(tasks, calls, marks, decisions)
            s = group["log"].get(method, [])
            stats[method] = {
                **{k: scores[k] for k in ("correct", "gain", "loss", "f1", "input_fraction",
                                           "input_saved", "replaced")},
                "incorrect": scores["replaced"] - scores["selected_correct"],
                "asked": len(s), "corrected": sum(r["corrected"] for r in s),
                "available": sum(bool(r["checked"]) for r in s),
            }
            exact[method] = [marks[r["id"]][side]["exact"] if side else r["exact"]
                             for r, side in zip(calls, decisions, strict=True)]
        top = stats["impact"]
        for k, ref in stats.items():
            checks[k] = {
                **pair(exact[k], exact["impact"]),
                "safe": (top["incorrect"] <= ref["incorrect"] and top["f1"] >= ref["f1"]
                         and top["correct"] >= ref["correct"]),
                "extra": 100 * (top["correct"] - ref["correct"]) >= 3 * size,
            }
        studies[name] = {"arms": stats, "vs": checks, "reviews": group["log"]["impact"]}
    tests = {}
    for k in studies["next"]["vs"]:
        both = [v["vs"][k] for v in studies.values()]
        tests[k] = all(s["safe"] for s in both) and any(s["extra"] for s in both)
    return {"trials": studies, "signal": tests}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--effect", type=Path, required=True)
    cli.add_argument("--queue", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Audit", folder.name, flush=True)
    prior = json.loads((RESULTS / "procedures.json").read_bytes())
    grades = json.loads((RESULTS / "procedure-scores.json").read_bytes())
    data = inputs(args.root, {"effect": args.effect, "queue": args.queue}, prior)
    results = propose(data, prior, grades)
    record = dict(protocol=PROTOCOL, original=hash_value([prior, grades]), inputs=data,
                  seal=hash_value(results))
    locked(record, prior, grades)
    save(folder / "fact-review.json", record)


if __name__ == "__main__":
    main()
