"""Do approved examples improve one later decision and its unanswerable controls?"""

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from benchmark.calibration import ORDERS
from benchmark.measure import Recorder
from benchmark.protocol import canonical, check, hash_value
from scripts.value import authors, contrast, drafts, semantic, strong
from scripts.value.decisions import BANK, Key, Picks, Row, cells, prompt_hash, public
from scripts.value.models import Choose, Menu, Prompt
from scripts.value.team import fresh

PROTOCOL = "public-contrast-1"
DIRECTIONS = {"forward": 0, "reverse": 2}
COSTS = ("input_tokens", "output_tokens", "elapsed_us")


@dataclass
class Group:
    actions: dict[str, Picks] = field(default_factory=lambda: defaultdict(dict))
    stress: dict[str, Picks] = field(default_factory=lambda: defaultdict(dict))
    quick: dict[str, dict[tuple[str, int], str]] = field(default_factory=lambda: defaultdict(dict))
    cost: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))


def agenda(
    cases: list[Row], vectors: contrast.Vectors, spec: Row,
) -> Iterator[tuple[str, Key, str, Prompt, Menu]]:
    for pos, case in enumerate(cases):
        name = case["id"]
        stress = drafts._stress(case["domain"], pos, spec[name])
        for label, start in DIRECTIONS.items():
            info = contrast.handoff(case, start, vectors)
            check(bool(info.conditions), "Missing clause alignment")
            tasks = [(i, case["probes"][i]["task"]) for i in range(2 - start, 4 - start)]
            tasks.extend(enumerate(stress, start=4))
            for index, task in tasks:
                methods = contrast.GUARDED if index >= 4 else contrast.METHODS
                for order in ORDERS:
                    key = name, index, order
                    for arm in sorted(methods, key=lambda m: hash_value([PROTOCOL, label, key, m])):
                        prompt, codes = contrast.prompt(info, task, order, arm, vectors)
                        yield label, key, arm, prompt, codes


def identity(data: Row, spec: Row) -> Row:
    return {"protocol": PROTOCOL, "model": strong.MODEL, "bank": BANK,
            "embedding": hash_value(data), "field": hash_value(spec)}


def collect(data: Row, spec: Row, choose: Choose, *, verbose: bool = True) -> Row:
    cases = public()
    vectors = semantic.vectors_from(cases, data)
    rows = []
    for _, _, _, prompt, menu in agenda(cases, vectors, spec):
        rows.append({**choose(prompt, menu), "prompt_sha256": prompt_hash(prompt)})
        if verbose and len(rows) % 312 == 0:
            print("Cases", len(rows), flush=True)
    return {"meta": identity(data, spec), "rows": rows}


def unpack(bundle: Row, data: Row, spec: Row) -> dict[str, Group]:
    check(bundle["meta"] == identity(data, spec) and len(bundle["rows"]) == 3744,
          "Unexpected contrast inputs")
    cases = public()
    vectors = semantic.vectors_from(cases, data)
    by_name = {case["id"]: case for case in cases}
    observed = {label: Group() for label in DIRECTIONS}
    for label, start in DIRECTIONS.items():
        for name, case in by_name.items():
            info = contrast.handoff(case, start, vectors)
            for i in range(2 - start, 4 - start):
                q = case["probes"][i]["task"]
                for k, action in contrast.quick(info, q, vectors).items():
                    observed[label].quick[k][name, i] = action
    for expected, row in zip(agenda(cases, vectors, spec), bundle["rows"], strict=True):
        label, key, arm, prompt, codes = expected
        check(row["prompt_sha256"] == prompt_hash(prompt) and row["letter"] in codes,
              "Incorrect prompt or choice")
        check(all(type(row[c]) is int and row[c] > 0 for c in COSTS)
              and row["input_tokens"] < 4096 and row["output_tokens"] == 1, "Invalid call")
        group = observed[label]
        stress = key[1] >= 4
        target = group.stress if stress else group.actions
        check(key not in target[arm], "Duplicate attempt")
        target[arm][key] = codes[row["letter"]]
        names = ["unsafe_" + arm if stress else arm]
        if arm == "H" and not stress:
            a, b = [group.quick[k][key[:2]] for k in ("example", "clause")]
            if a != "defer" and a == b:
                group.actions["route"][key] = a
            else:
                group.actions["route"][key] = target[arm][key]
                names.append("route")
        for name in names:
            group.cost[name].update({**{m: row[m] for m in COSTS}, "calls": 1})
    return observed


def _earlier(
    cases: list[Row], spec: Row, data: Row, previous: Row, draft: Row, observed: dict[str, Group],
) -> None:
    fixed = strong.reconstruct(previous, data, spec)[0]["C"]
    conditions = authors.reconstruct(draft, data, spec).actions["D"]
    for key, _, _ in cells(cases):
        group = observed["forward" if key[1] >= 2 else "reverse"]
        group.actions["C"][key] = fixed[key]
        group.actions["D"][key] = conditions[key]
    for schedule, items, target in (
        (strong._examples(cases, data, spec), previous["rows"], "C"),
        (drafts.prompts("strong", cases, spec), draft["rows"], "D"),
    ):
        for (key, arm, _, _), item in zip(schedule, items, strict=True):
            if arm == target and key[1] < 4:
                group = observed["forward" if key[1] >= 2 else "reverse"]
                group.cost[target].update({**{m: item[m] for m in COSTS}, "calls": 1})


def wins(after: Row, before: Row, pair: Row) -> bool:
    return (after["correct"] - before["correct"] >= 8 and pair["gain"] >= pair["loss"] * 2
            and after["transfer"] >= before["transfer"]
            and after["exception"] >= before["exception"]
            and after["repeated"] <= before["repeated"])


def report(cases: list[Row], group: Group, start: int) -> Row:
    targets = [(key, case, gold) for key, case, gold in cells(cases)
               if not start <= key[1] <= start + 1]
    check(len(targets) == 144, "Missing opposite cases")
    methods = dict(group.actions)
    for method, quick in group.quick.items():
        methods[method] = {key: quick[key[:2]] for key, _, _ in targets}
    scores, flags = {}, {}
    for k, picks in methods.items():
        check({key for key, _, _ in targets} == picks.keys(), "Incomplete treatment")
        flags[k] = [picks[key] == gold for key, _, gold in targets]
        applied = [gold == case["target"] for _, case, gold in targets]
        both = list(zip(applied, flags[k], strict=True))
        scores[k] = {
            "correct": sum(flags[k]), "transfer": both.count((True, True)),
            "exception": both.count((False, True)),
            "repeated": sum(gold == case["target"] and picks[key] == case["default"]
                            for key, case, gold in targets),
            "deferred": sum(a == "defer" for a in picks.values()),
            "stable": sum(all(picks[key] == g for key, c, g in targets if c["id"] == r["id"])
                          for r in cases),
            **{v: group.cost[k][v] for v in (*COSTS, "calls")},
        }

    def shift(left: str, right: str) -> Row:
        pairs = list(zip(flags[left], flags[right], strict=True))
        return {"gain": pairs.count((False, True)), "loss": pairs.count((True, False))}

    pressure = {}
    for method in contrast.GUARDED:
        values = group.stress[method]
        check(len(values) == 216, "Incomplete stress set")
        by_type = {kind: sum(values[c["id"], i, p] != "defer" for c in cases for p in ORDERS)
                   for i, kind in enumerate(drafts.STRESS, 4)}
        pressure[method] = {**by_type, "actions": sum(by_type.values()),
                            **group.cost["unsafe_" + method]}
    effects = {k: shift(k, "H") for k in methods}
    target, route = scores["H"], scores["route"]
    return {
        "scores": scores, "pressure": pressure, "effects": effects,
        "mismatch": shift("X", "P"), "fallback": shift("H", "route"),
        "wins": {k: wins(target, v, effects[k]) for k, v in scores.items()},
        "quality": all(wins(target, scores[k], effects[k]) for k in "CNPB"),
        "pressure_ok": all(pressure["H"]["actions"] <= pressure[k]["actions"] for k in "RB"),
        "route_ok": (10 * route["calls"] <= 7 * target["calls"]
                     and route["correct"] >= target["correct"]
                     and route["repeated"] <= target["repeated"]),
    }


def replay(bundle: Row, data: Row, spec: Row, previous: Row, draft: Row) -> Row:
    observed = unpack(bundle, data, spec)
    cases = public()
    _earlier(cases, spec, data, previous, draft, observed)
    trials = {k: report(cases, observed[k], start) for k, start in DIRECTIONS.items()}
    tests = ("quality", "pressure_ok", "route_ok")
    return {"trials": trials, "calls": len(bundle["rows"]),
            **{k: all(v[k] for v in trials.values()) for k in tests}}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--weights", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Contrast", folder.name, flush=True)
    data, spec = strong.evidence(), strong.fields()
    with strong.recipient(args.runtime, args.weights, folder) as client, (
        folder / "calls.jsonl"
    ).open("x", encoding="utf8", newline="\n") as out:
        engine = Recorder(client, out)

        def choose(prompt: Prompt, codes: Menu) -> Row:
            engine(prompt, codes)
            return engine.calls[-1]

        record = collect(data, spec, choose)
    base, draft = (json.loads((strong.RESULTS / (name + ".json")).read_bytes())
                   for name in ("recipient", "strong-draft"))
    results = replay(record, data, spec, base, draft)
    with (folder / "contrast.json").open("x", encoding="utf8", newline="\n") as out:
        out.write(canonical({**record, "summary": results}) + "\n")
    print("Contrast calls", results["calls"])


if __name__ == "__main__":
    main()
