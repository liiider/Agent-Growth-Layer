"""Score the two actual readers and re-use M on every non-direct branch."""

import argparse
import json
import re
from pathlib import Path

from benchmark.measure import Recorder
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as metric
from scripts.value import answers, context_sources, folds
from scripts.value import positive as p
from scripts.value.decisions import Row, prompt_hash
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.models import Prompt
from scripts.value.positive_inputs import META, WIKI, winner
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import MODEL, recipient
from scripts.value.team import fresh

ARMS = "FM" + p.SHORTCUTS


def marks(case: Row) -> Row:
    first, second = case["options"]
    refs = case["references"]
    options = {"left": first, "right": second, "neither": "UNKNOWN"}
    return {"winner": winner([first, second], refs),
            "marks": {k: metric.evaluate(value, refs) for k, value in options.items()}}


def paired(items: list[Row], truth: Row, calls: list[Row]) -> list[Row]:
    check(len(calls) == 2 * len(items) and truth.keys() == {r["id"] for r in items},
          "Incomplete positive capture")
    results = []
    for i, q in enumerate(items):
        records = {}
        for j, k in enumerate(p.order(q["id"])):
            call = calls[i * 2 + j]
            check(call["call"] == i * 2 + j and call["letter"] in p.CODES
                  and call["prompt_sha256"] == q["prompts"][k]
                  and 0 < call["input_tokens"] < 4096 and call["output_tokens"] == 1
                  and call["elapsed_us"] > 0, "Different positive reader record")
            records[k] = call
        answers_by_arm = {}
        for arm in ARMS:
            direct = q["picks"].get(arm)
            model = records["F" if arm == "F" else "M"]
            side = direct or p.CODES[model["letter"]]
            read = (arm != "F" and not direct) or arm == "T"
            inference = 0 if direct else model["elapsed_us"]
            lookup = q["search_us"] if read else 0
            total = q["extract_us"] + q["times"].get(arm, 0) + lookup + inference
            answers_by_arm[arm] = {
                "id": q["id"], "arm": arm, "direct": bool(direct), "side": side,
                "elapsed_us": total, "model_us": inference, "search_us": lookup,
                "input_tokens": 0 if direct else model["input_tokens"],
                "output_tokens": int(not direct), "finish": "stop", "passages": 0,
                "prompt_sha256": model["prompt_sha256"] if not direct else hash_value([arm, side]),
                **truth[q["id"]]["marks"][side],
            }
        results.append(answers_by_arm)
    return results


def summarize(rows: list[Row]) -> Row:
    return {
        **metric.summarize(rows, with_clips=False), "n": len(rows),
        "model_us": sum(r["model_us"] for r in rows),
        "search_us": sum(r["search_us"] for r in rows),
        "direct": sum(r["direct"] for r in rows),
        "direct_correct": sum(r["direct"] and r["exact"] for r in rows),
    }


def compare(items: list[Row], all_results: list[Row], prior: str, new: str) -> Row:
    first = [r[prior] for r in all_results]
    second = [r[new] for r in all_results]
    by_group = []
    for i in range(FOLDS):
        block = [r for q, r in zip(items, all_results, strict=True) if q["fold"] == i]
        by_group.append(sum(r[new]["exact"] - r[prior]["exact"] for r in block))
    left, right = summarize(first), summarize(second)
    saved_input = 1 - right["input_tokens"] / max(1, left["input_tokens"])
    saved_time = 1 - right["elapsed_us"] / max(1, left["elapsed_us"])
    stronger = (right["em"] + 1e-12 >= left["em"] + 0.15
                and right["input_tokens"] <= left["input_tokens"])
    cheaper = (left["input_tokens"] > 0 and saved_input >= 0.50 and saved_time >= 0.50
               and right["em"] >= left["em"])
    stable = (len(first) >= 100 and {q["fold"] for q in items} == set(range(FOLDS))
              and sum(n >= 0 for n in by_group) >= 4)
    return {
        "stronger": stronger, "cheaper": cheaper, "group_delta": by_group,
        "passes_size": stable, "passed": (
            stable and (stronger or cheaper) and right["f1"] >= left["f1"]
        ),
        "saved_input": saved_input if left["input_tokens"] else None,
        "saved_time": saved_time, "delta": right["em"] - left["em"],
        "gained": sum(not a["exact"] and b["exact"] for a, b in zip(first, second, strict=True)),
        "lost": sum(a["exact"] and not b["exact"] for a, b in zip(first, second, strict=True)),
    }


def validate(plan: Row, graded: Row, groups: list[int], keys: list[str]) -> None:
    check(plan["meta"] == META and len(plan["rows"]) == 246, "Changed positive trial")
    context_sources.validate(WIKI, plan["official"])
    cases = plan["rows"]
    check(len({r["id"] for r in cases}) == len(cases) and 1000 == len(keys) == len(groups),
          "Repeated question")
    for q in cases:
        i = q["index"]
        check(0 <= i < len(keys) and keys[i] == q["id"] and groups[i] == q["fold"]
              and q["role"] in {"direct", "linked"}
              and all(re.fullmatch(r"[a-f0-9]{64}", q["prompts"][k]) for k in "FM")
              and bool(set(q["signs"].values()) & {"lt", "gt"})
              and set(q["times"]) == set(q["picks"]) == set(p.SHORTCUTS)
              and min(q["search_us"], q["extract_us"], *q["times"].values()) >= 0,
              "Changed eligibility or measurement")
        scored = graded[q["id"]]
        right = []
        for side, data in scored["marks"].items():
            metric.verify_grade(data)
            if side in p.SIDES:
                check(data["prediction_sha256"] == q["options"][p.SIDES.index(side)],
                      "Option mismatch")
                if data["exact"]:
                    right.append(side)
            else:
                check(side == "neither" and data["abstained"], "Incorrect defer mark")
        check(scored["winner"] == (right[0] if len(right) == 1 else "neither"),
              "Different historical answer")
    for held in range(FOLDS):
        _, previous, _, _ = crossfit(held)
        prior = {r["id"]: graded[r["id"]]["winner"] for r in cases if r["fold"] in previous}
        known = p.history(held, cases, prior)
        report = plan["folds"][str(held)]
        check(report["prior"] == hash_value(prior) and report["digest"] == hash_value(known)
              and report["patterns"] == sum(map(len, known.values())) and len(prior) == report["n"],
              "Different Mem0 corpus")
        for q in (r for r in cases if r["fold"] == held):
            choices, _ = p.interpret(q, known.get(q["workflow"], {}), q["hits"])
            check(q["picks"] == choices, "Different memory decision")


def replay(bundle: Row, plan: Row, ranking: Row, index: Row) -> Row:
    check(hash_value(plan) == bundle["study"] and bundle["model"] == MODEL, "Changed inputs")
    graded = bundle["grades"]
    validate(plan, graded, [r["fold"] for r in ranking["studies"][WIKI]["rows"]], index["keys"])
    cases = plan["rows"]
    results = paired(cases, graded, bundle["calls"])
    metrics = {arm: summarize([r[arm] for r in results]) for arm in ARMS}
    tests = {
        new: {old: compare(cases, results, old, new) for old in checks}
        for new, checks in (("M", "F"), ("G", "FMTLNA"), ("J", "FMTLNA"))
    }
    groups = [r["fold"] for r in cases]
    return {
        "n": len(cases), "total": 1000, "calls": len(bundle["calls"]),
        "setup_us": sum(s["write_read_us"] for s in plan["folds"].values()),
        "arms": metrics, "comparisons": tests, "main": tests["G"]["M"]["passed"],
        "architecture": [k for k in "GJ" if all(tests[k][a]["passed"] for a in "TLN")],
        "roles": {
            role: {a: summarize([v[a] for q, v in zip(cases, results, strict=True)
                                 if q["role"] == role]) for a in ARMS}
            for role in ("direct", "linked")
        },
        "sensitivity": folds.compare([r["M"] for r in results], [r["G"] for r in results], groups),
    }


def wire(messages: Prompt) -> Prompt:
    # Artifact keys are sorted. The frozen Recorder hashes the actual insertion order.
    check([m.get("role") for m in messages] == ["system", "user"] and all(
        set(m) == {"role", "content"} and isinstance(m["content"], str) for m in messages
    ), "Invalid comparison prompt")
    return [{"role": m["role"], "content": m["content"]} for m in messages]


def run(runtime: Path, weights: Path, folder: Path, inputs: Path) -> None:
    plan = json.loads((inputs / "positive-inputs.json").read_bytes())
    prompts = answers.verified(inputs / "prompts.json", plan["prompts"])
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        recorder = Recorder(client, stream)
        for i, row in enumerate(plan["rows"], 1):
            for arm in p.order(row["id"]):
                prompt = wire(prompts[row["id"]][arm])
                check(prompt_hash(prompt) == row["prompts"][arm], "Changed reader input")
                recorder(prompt, p.CODES)
            if i % 50 == 0:
                print(i, "pairs", flush=True)
    references = answers.verified(inputs / "references.json", plan["references"])
    result = {
        "study": hash_value(plan), "model": MODEL,
        "calls": [json.loads(line) for line in journal.read_bytes().splitlines()],
        "grades": {k: marks(case) for k, case in references.items()},
    }
    result["summary"] = replay(
        result, plan, json.loads((RESULTS / "ranking.json").read_bytes()),
        json.loads((RESULTS / f"{WIKI}-reading.json").read_bytes()),
    )
    save(folder / "positive.json", result)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--weights", required=True, type=Path)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Reader pairs", folder.name, flush=True)
    run(args.runtime, args.weights, folder, args.inputs)


if __name__ == "__main__":
    main()
