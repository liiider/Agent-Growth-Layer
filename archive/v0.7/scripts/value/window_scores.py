"""Attribute transfer to the model reader only, with a separate execution comparison."""

from collections import Counter

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, positive, votes, window_run, windows
from scripts.value import projection_scores as metrics
from scripts.value import window_pack as pack
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.strong import MODEL


def compare(old: list[Row], new: list[Row], groups: list[int], setup: int, added: int) -> Row:
    paired = metrics._vs(old, new, groups)
    a, b = metrics.summarize(old), metrics.summarize(new)
    reliable = b["f1"] >= a["f1"] and sum(x >= 0 for x in paired["folds"]) >= 4
    more = reliable and paired["delta"] + 1e-12 >= .15
    strong = more and b["input_tokens"] <= a["input_tokens"]
    cheap = reliable and b["em"] >= a["em"] and paired["saved_input"] >= .5
    full = 1 - (b["elapsed_us"] + added) / (a["elapsed_us"] + setup)
    return {
        **paired, "quality": more, "with_setup": full,
        "passed": strong or (cheap and paired["saved_time"] >= .5),
        "paid": strong or (cheap and full >= .5),
        **{k: value for k, value in answer_scoring.paired_changes(old, new).items()
           if k in ("same_input", "unstable")},
    }


def assess(task: Row, arm: str, marks: Row, call: Row, load: int) -> Row:
    side = positive.CODES[call["letter"]]
    search = task["search_us"] if arm in "MJ" else 0
    return {
        **marks[side], "id": task["id"], "arm": arm, "letter": call["letter"],
        "prompt_sha256": call["prompt"], "input_tokens": call["input_tokens"],
        "elapsed_us": (task["extract_us"] + load + call["prep_us"] + search + call["elapsed_us"]),
        "model_us": call["elapsed_us"], "output_tokens": 1, "passages": 0, "finish": "stop",
    }


def check_transfer(plan: Row, base: Row, old: Row, raw: Row) -> set[str]:
    check(plan["protocol"] == windows.STUDY and plan["wire"] == pack.WIRE
          and plan["model"] == MODEL and plan["base"] == hash_value(base)
          and plan["history"] == hash_value(old) and raw["study"] == hash_value(plan)
          and set(plan["folds"]) == {str(i) for i in range(FOLDS)}
          and set(raw["trials"]) == {f + k for f, k in window_run.groups()},
          "Changed reader or study roster")
    senders = set()
    for f, locked in plan["folds"].items():
        held = int(f)
        prior = pack.history(held, base["rows"], old["grades"])
        ledger, guides = windows.teach(held, prior)
        writer = locked["writer"]
        senders.add(writer["process"])
        local = [q for q in base["rows"] if q["fold"] == held]
        check(writer["prior"] == hash_value(prior) and writer["methods"] == hash_value(guides)
              and writer["counts"] == hash_value(ledger) == base["folds"][f]["digest"]
              and writer["elapsed_us"] > 0
              and locked["lookup"] == hash_value({q["id"]: q["hits"] for q in local}),
              "Changed cross-window handover")
        for job, record in zip(locked["rows"], local, strict=True):
            check(job["id"] == record["id"] and all(
                job["prompts"][k] == record["prompts"][k] for k in "FM"
            ), "Control input changed")
    check(len(senders) == FOLDS, "Repeated writer")
    return senders


def _summarize(rows: list[Row], setup: int, boot: int) -> Row:
    return {
        **metrics.summarize(rows), "setup_us": setup, "boot_us": boot,
        "model_us": sum(q["model_us"] for q in rows),
        "letters": dict(Counter(q["letter"] for q in rows)),
    }


def replay(read: votes.Read) -> Row:
    plan, raw = read("windows-inputs"), read("windows")
    base, old = read("positive-inputs"), read("positive")
    senders = check_transfer(plan, base, old, raw)
    processes = set(senders)
    by_id = {q["id"]: q for q in base["rows"]}
    table = {k: {} for k in windows.ARMS}
    repeats = Counter()
    boot = Counter()
    changes = set()
    predictions = {}
    originals = [(q["id"], k) for q in base["rows"] for k in positive.order(q["id"])]
    recorded = dict(zip(originals, old["calls"], strict=True))
    for fold, k in window_run.groups():
        trial = raw["trials"][fold + k]
        meta, calls = trial["reader"], trial["calls"]
        window_run.validate(meta, calls, plan["folds"][fold], k)
        check(meta["process"] not in processes, "Reused process")
        processes.add(meta["process"])
        boot[k] += meta["boot_us"]
        unit, extra = divmod(meta["load_us"], len(calls))
        for i, call in enumerate(calls):
            key = call["id"]
            marks = old["grades"][key]["marks"]
            row = assess(by_id[key], k, marks, call, unit + int(i < extra))
            table[k][key] = row
            if k in "FM":
                repeats[k] += int(recorded[key, k]["letter"] != call["letter"])
            signature = call["prompt"]
            if predictions.setdefault(signature, call["letter"]) != call["letter"]:
                changes.add(signature)
    check(all(v.keys() == by_id.keys() for v in table.values()) and len(by_id) == 246,
          "Changed number of comparisons")
    writes = sum(r["writer"]["elapsed_us"] for r in plan["folds"].values())
    storage = sum(r["write_read_us"] for r in base["folds"].values())
    costs = {k: (writes + storage if k in "MGJD" else 0) for k in windows.ARMS}
    groups = [r["fold"] for r in base["rows"]]
    arms = {k: [cases[key] for key in by_id] for k, cases in table.items()}
    pairs = {
        a + b: compare(arms[a], arms[b], groups, costs[a], costs[b])
        for a, b in ("FG", "MG", "HG", "FM", "FH", "ZD", "JD", "ZJ")
    }
    return {
        "calls": sum(map(len, arms.values())), "writers": len(senders),
        "readers": len(processes) - len(senders), "repeat_changes": dict(repeats),
        "prompts": len(predictions), "inconsistent": len(changes), "write_us": writes,
        "storage_us": storage, "pairs": pairs,
        "arms": {k: _summarize(v, costs[k], boot[k]) for k, v in arms.items()},
        "support": {condition: {metric: all(pairs[key][metric] for key in targets)
                                for metric in ("quality", "passed", "paid")}
                    for condition, targets in (("natural", ("FG", "MG", "HG")),
                                               ("missing", ("ZD", "JD")))},
    }
