"""Pass recorded 4B observations to two recipients through the real local SDK."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

from agent_growth import GrowthEngine

from benchmark.calibration import ORDERS
from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import BANK, Key, Picks, Row, evaluate, public
from scripts.value.efficiency import summarize
from scripts.value.strong import evidence, fields, reconstruct
from scripts.value.strong import replay as replay_recipient
from scripts.value.team import ROLES, Workflow, elapsed, fresh, plan, seed, withdraw


def jobs(flow: Workflow, observations: Picks) -> dict[Key, Row]:
    result: dict[Key, Row] = {}
    for i in range(4):
        for pos, order in enumerate(ORDERS):
            key = (flow.name, i, order)
            state = observations[key]
            check(state in flow.initial or state == "defer", "Unknown observation")
            value = None if state == "defer" else state
            result[key] = flow.request(f"read-{i}-{order}", value, ROLES[(i + pos) % 2])
    return result


def exercise(flow: Workflow, observations: Picks, engine: GrowthEngine) -> Row:
    owner = flow.open(engine)
    pending = seed(owner, flow)
    owner.activate(pending.draft, review_id=pending.review)
    requests = list(jobs(flow, observations).values())
    reader = flow.open(GrowthEngine(engine.database))
    start = perf_counter_ns()
    answers = reader.decide_many(requests)
    duration = elapsed(start)
    withdraw(owner, pending)
    check(reader.decide(**{**requests[0], "run_id": "after"}).action is None,
          "Withdrawal did not reach recipient")
    receipts = [reader.trace(answer.run_id) for answer in answers]
    for decision, receipt in zip(answers, receipts, strict=True):
        check(all(receipt[k] == v for k, v in decision.model_dump().items()), "Inconsistent trace")
    return {"id": flow.name, "publication": pending.witness(), "us": duration,
            "receipts": receipts, "withdrawn": True}


def verify(flow: Workflow, observations: Picks, row: Row) -> Picks:
    check(row["id"] == flow.name and row["withdrawn"] is True and type(row["us"]) is int
          and row["us"] > 0, "Invalid delivery")
    choices = {}
    for (key, job), receipt in zip(jobs(flow, observations).items(), row["receipts"], strict=True):
        expected = flow.initial.get(observations[key])
        check(receipt["run_id"] == job["run_id"] and receipt["role"] == job["role"]
              and receipt["action"] == expected
              and receipt["reason"] == ("matched" if expected else "unknown")
              and all(receipt[k] == v for k, v in row["publication"].items()),
              "Wrong action, request or publication")
        choices[key] = receipt["action"] or "defer"
    return choices


def replay(payload: Row, bundle: Row, data: Row, spec: Row) -> Row:
    check(payload["bank"] == BANK and payload["recipient"] == hash_value(bundle),
          "Wrong recipient trace")
    recorded = replay_recipient(bundle, data, spec)
    controls, observations, _ = reconstruct(bundle, data, spec)
    answers: Picks = {}
    cases = public()
    for case, row in zip(cases, payload["rows"], strict=True):
        name = case["id"]
        answers.update(verify(plan(name, case["domain"], spec[name]), observations, row))
    check(answers == controls["F"], "Disagreement with static table")
    extended = [{**c, "actions": {**c["actions"], "defer": ""}} for c in cases]
    scores = evaluate(extended, answers)
    check(all(recorded["F"][k] == v for k, v in scores.items()), "Score changed")
    return {
        "sdk_decisions": len(answers), "score": scores,
        "deferred": sum(v == "defer" for v in answers.values()),
        "batch_us": sum(row["us"] for row in payload["rows"]), "static_differences": 0,
        **summarize(bundle, data, spec),
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--recipient", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    data, spec = evidence(), fields()
    bundle = json.loads(args.recipient.read_bytes())
    payload: Row
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
    else:
        _, observations, _ = reconstruct(bundle, data, spec)
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        engine = GrowthEngine(folder / "read.db")
        rows = [exercise(plan(c["id"], c["domain"], spec[c["id"]]), observations, engine)
                for c in public()]
        payload = {"bank": BANK, "recipient": hash_value(bundle), "rows": rows}
        payload["summary"] = replay(payload, bundle, data, spec)
        with (folder / "read.json").open("x", encoding="utf8", newline="\n") as f:
            f.write(canonical(payload) + "\n")
    result = replay(payload, bundle, data, spec)
    check(payload["summary"] == result, "Replay summary changed")
    print(canonical({k: v for k, v in result.items() if k not in {"paired", "estimates"}}))


if __name__ == "__main__":
    main()
