"""Remove access to target fields while retaining only the authorized training examples."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, answers, probe_scores, probe_study
from scripts.value import compare_passages as cp
from scripts.value import execution_methods as methods
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import FIELDS
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

MASKS = tuple(s for size in range(len(FIELDS) + 1) for s in combinations(FIELDS, size))
Choice = tuple[str | None, int]


def expected(words: cp.Words) -> tuple[str, str] | None:
    answers = [(f, sign) for f in FIELDS for sign in ("lt", "gt")
               if cp._expert(words, {f: sign}) == "left"]
    return answers[0] if len(answers) == 1 else None


def oracle(root: Path, read: probe_scores.Read) -> Row:
    cases = read("probe-inputs")["sources"][WIKI]
    reference = json.loads(BASELINE.read_bytes())["datasets"][WIKI]
    entries = load_inputs(root, WIKI, reference)
    fixed = read("ranking")["summary"][WIKI]["selection"]
    ranks = [{"R": [], "P": [], "T": []} for _ in entries]
    prompts, _, _ = answer_sources.prepare(root, WIKI, entries, ranks, fixed, count=1000)
    result = {}
    for item, q in zip(prompts, sorted(cases, key=lambda r: r["id"]), strict=True):
        if "workflow" not in q:
            continue
        check(item["id"] == q["id"] and hash_value(answers.render(item, "S")) == q["prompt"],
              "Other task or excerpts")
        names = [s.partition("\n")[0].strip() for s in item["passages"]["S"]]
        parts = cp._match(cp.words(item["question"]), names)
        check(parts is not None, "Missing pair")
        assert parts is not None
        tokens = tuple(t for t in parts[0] if t not in cp.FILLER)
        check(hash_value(tokens) == q["workflow"] and cp._expert(tokens, q["signs"]) == q["expert"],
              "Different question group or manual answer")
        code = expected(tokens)
        result[q["workflow"]] = list(code) if code else None
    return {"source": hash_value(cases), "rules": result}


def _one(field: str, sign: str, signs: Row) -> Choice:
    actual = signs.get(field)
    if actual not in ("gt", "lt"):
        return None, int(actual is not None)
    return ("left" if sign == actual else "right"), 1


def advice(q: methods.Question, mask: tuple[str, ...]) -> dict[str, Choice]:
    check(mask in MASKS, "Unknown access scope")
    signs = {k: v for k, v in q.signs.items() if k in mask}
    visible = set(signs)
    projected = [({k: v for k, v in h.items() if k in visible}, w) for h, w in q.history]
    given = "lt" if q.direction == "min" else "gt"
    choices: dict[str, Choice] = {"sdk": _one(q.field, given, signs)}
    for k in ("exact", "mirror", "nearest"):
        choices[k] = methods.lookup(q.history, signs, k), len(signs)
    for k, mode in (("projected", "exact"), ("swapped", "mirror")):
        choices[k] = methods.lookup(projected, signs, mode), len(signs)
    names = [f for f in FIELDS if methods.lookup(q.history, {f: "lt"}, "field")]
    inputs = {f: signs[f] for f in names if f in visible}
    choices["field"] = methods.lookup(q.history, inputs, "field"), len(inputs)
    supported = []
    for f in mask:
        sub = [({f: h[f]} if f in h else {}, w) for h, w in q.history]
        if methods.lookup(sub, {f: "lt"}, "field"):
            supported.append(f)
    sides = {methods.lookup([({f: h[f]}, w) for h, w in q.history],
                            {f: signs[f]}, "field") for f in supported if f in signs}
    selected = sides.pop() if len(sides) == 1 else None
    choices["guarded"] = selected, len(visible.intersection(supported))
    return choices


def outcome(available: bool, truth: str, side: str | None) -> str:
    if not available:
        return "unsupported" if side else "withheld"
    if not side:
        return "missed"
    return "correct" if side == truth else "wrong"


def summarize(trials: list[tuple[str, bool, str, dict[str, Choice]]]) -> Row:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    affected: dict[str, set[str]] = defaultdict(set)
    for key, available, truth, decisions in trials:
        for method, (choice, seen) in decisions.items():
            status = outcome(available, truth, choice)
            counts[method][status] += 1
            counts[method]["fields"] += seen
            if status == "unsupported":
                affected[method].add(key)
    size = sum(valid for _, valid, _, _ in trials)
    summary = {}
    for k, c in counts.items():
        passed = 100 * c["correct"] >= 95 * size and not c["wrong"] and not c["unsupported"]
        summary[k] = {**c, "affected": len(affected[k]), "passed": passed}
    return {"available": size, "blocked": len(trials) - size, "scores": summary}


def replay(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    source = read("visibility")
    check(hash_value(cases) == source["source"] and source["rules"].keys()
          == {r["workflow"] for r in cases if "workflow" in r}, "Unpaired fields")
    context = {q["id"]: q for q in cases}
    trials, count = [], Counter()
    for h in range(FOLDS):
        past = [probe_study._strip(q) for q in cases if q["fold"] != h]
        held = [probe_study._strip(q) for q in cases if q["fold"] == h]
        labels = {q["id"]: grades[WIKI][q["id"]] for q in past if "workflow" in q}
        rules, _ = methods.authorize(past, labels)
        for q in methods.questions(past, held, rules):
            current = context[q.key]
            code = source["rules"][current["workflow"]]
            if not code:
                count["no_reference"] += 1
                continue
            field, sign = code
            check(field in FIELDS and sign in ("lt", "gt")
                  and _one(field, sign, q.signs)[0] == current["expert"], "Different reference")
            count["checked"] += 1
            count["different"] += int(field != q.field or (sign == "lt") != (q.direction == "min"))
            count["natural_gap"] += int(not current["expert"])
            for mask in MASKS:
                available = field in mask and q.signs.get(field) in ("lt", "gt")
                trials.append((q.key, available, truth[q.key], advice(q, mask)))
    check(count["checked"] + count["no_reference"] == 237, "Unexpected coverage")
    return {"limits": count, "summary": summarize(trials), "trace": hash_value(trials),
            "by_mask": {"-".join(m) or "empty": summarize(trials[i::len(MASKS)])
                        for i, m in enumerate(MASKS)}}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Visibility", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    save(folder / "visibility.json", oracle(args.root, read))


if __name__ == "__main__":
    main()
