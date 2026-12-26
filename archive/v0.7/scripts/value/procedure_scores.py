"""Score previously frozen, local title choices against fixed model calls. No model reruns."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answers
from scripts.value import procedure_inputs as frozen
from scripts.value.decisions import Row
from scripts.value.procedures import ROLES, SIDES, WORKERS
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh


def _aligned(row: Row, baseline: Row, options: Row) -> None:
    check(row["id"] == baseline["id"] and row["prompt"] == baseline["prompt_sha256"],
          "Mismatched prompt or question")
    answer_scoring.verify(baseline, with_clips=False)
    check(options.keys() == row.get("options", {}).keys(), "Missing comparison option")
    for side, grade in options.items():
        check(row["options"][side] == grade["prediction_sha256"]
              and baseline["reference_sha256"] == grade["reference_sha256"]
              and baseline["reference"] == grade["reference"]
              and grade.keys() == {"prediction", "reference", "overlap", "abstained", "exact",
                                   "answer_sha256", "prediction_sha256", "reference_sha256"},
              "Title or reference changed")
        answer_scoring.verify({**baseline, **grade}, with_clips=False)


def measure(
    rows: list[Row], original: list[Row], grades: Row, choices: list[str | None],
) -> Row:
    check(len(rows) == len(original) == len(choices) > 0
          and grades.keys() == {r["id"] for r in rows if "options" in r},
          "Incomplete recipient comparison")
    changed = []
    results = []
    roles = dict.fromkeys(ROLES, 0)
    gain = loss = matches = 0
    for row, old, side in zip(rows, original, choices, strict=True):
        options = grades.get(row["id"], {})
        _aligned(row, old, options)
        if side is None:
            results.append(old)
            continue
        check(side in options, "Choice missing from frozen input")
        score = options[side]
        changed.append(old)
        gain += score["exact"] and not old["exact"]
        loss += old["exact"] and not score["exact"]
        roles[row["role"]] += score["exact"] - old["exact"]
        matches += score["exact"]
        results.append(score)
    n = len(rows)
    f1 = fmean(map(answer_scoring._f1, results))
    before_f1 = fmean(map(answer_scoring._f1, original))
    tokens = sum(v["input_tokens"] for v in original)
    saved = sum(v["input_tokens"] for v in changed)
    signal = (100 * (gain - loss) >= 5 * n and f1 >= before_f1 and 100 * saved >= 15 * tokens
              and gain >= 2 * loss)
    return {
        "n": n, "correct": sum(r["exact"] for r in results), "f1": f1, "role_net": roles,
        "replaced": len(changed), "selected_correct": matches,
        "gain": gain, "loss": loss, "double_harm": gain - 2 * loss,
        "still_wrong": len(changed) - matches - loss,
        "input_saved": saved, "input_fraction": saved / tokens,
        "output_saved": sum(v["output_tokens"] for v in changed),
        "time_saved_us": sum(v["elapsed_us"] for v in changed),
        "signal": signal, "large": (10 * (gain - loss) >= n or 5 * len(changed) >= n),
    }


def trial(
    name: str, inputs: Row, marks: Row, predictions: Row, original: Row,
) -> Row:
    source, stage, arm, size = frozen.TRIALS[name]
    check(marks["lock"] == hash_value(inputs) and original["source"] == source,
          "Wrong option lock or dataset")
    old = [r for r in original["rows"] if r["arm"] == arm]
    check(len(old) == size, "Missing model calls")
    rows = inputs["trials"][name]
    scores = {k: measure(rows, old, marks["scores"][name], picks)
              for k, picks in predictions[name].items()}
    team = scores["team"]
    margin = 2 * size
    people = max(scores[k]["correct"] for k in (*WORKERS, "rotated"))
    cross = all(team["role_net"][k] >= scores["own"]["role_net"][k] for k in ROLES)
    return {
        "control": stage + "/" + arm, "baseline": answer_scoring.summarize(old, with_clips=False),
        "arms": scores,
        "pooled": 100 * (team["correct"] - people) >= margin,
        "shared": cross and 100 * (team["correct"] - scores["own"]["correct"]) >= margin,
        "beats_expert": (100 * (team["correct"] - scores["expert"]["correct"]) >= margin
                         and team["input_saved"] >= scores["expert"]["input_saved"]),
    }


def outcomes(original: list[Row], grades: Row, choices: Row) -> Row:
    """Derive paired outcomes after the individual trial has verified every sealed option."""
    model = [row["exact"] for row in original]
    correct = {"model": model}
    for name, decisions in choices.items():
        correct[name] = [
            row["exact"] if side is None else grades[row["id"]][side]["exact"]
            for row, side in zip(original, decisions, strict=True)
        ]
    unique = [i for i, side in enumerate(choices["team"])
              if side and not any(choices[w][i] for w in WORKERS)]
    return {"ids": [r["id"] for r in original], "correct": correct,
            "unique": {"n": len(unique), "before": sum(model[i] for i in unique),
                       "after": sum(correct["team"][i] for i in unique)}}


def interaction(first: Row, second: Row) -> Row:
    """Distinguish changing the processor alone from also changing its input ranking."""
    check(first["ids"] == second["ids"], "Unpaired comparison conditions")

    def changes(left: list[bool], right: list[bool]) -> Row:
        pairs = list(zip(left, right, strict=True))
        return {"gain": pairs.count((False, True)), "loss": pairs.count((True, False))}

    def detail(group: Row) -> Row:
        flags = group["correct"]
        return {"unique": group["unique"],
                "vs_team": {k: changes(v, flags["team"]) for k, v in flags.items()}}

    a, b = first["correct"], second["correct"]
    return {"first": detail(first), "second": detail(second),
            "joint": {k: changes(a["model"], b[k]) for k in b},
            "rerank": {k: changes(a[k], b[k]) for k in b}}


def replay(inputs: Row, marks: Row, studies: Row, models: Row) -> Row:
    predictions = frozen.replay(inputs, studies)
    check(marks["scores"].keys() == frozen.TRIALS.keys(), "Incomplete title scores")
    reports = {name: trial(name, inputs, marks, predictions, models[f"{source}-{stage}"])
               for name, (source, stage, _, _) in frozen.TRIALS.items()}

    def resolved(name: str) -> Row:
        source, stage, arm, _ = frozen.TRIALS[name]
        rows = [r for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm]
        return outcomes(rows, marks["scores"][name], predictions[name])

    pairs = {k: interaction(resolved(k), resolved(k + "_m")) for k in ("main", "next")}
    primary = [reports[k] for k in ("main", "next")]
    clears = all(p["arms"]["team"]["signal"] for p in primary)
    outside = ("hot", "hot_b")
    combined = measure(
        [r for k in outside for r in inputs["trials"][k]],
        [r for k in outside for source, stage, arm, _ in [frozen.TRIALS[k]]
         for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm],
        {key: v for k in outside for key, v in marks["scores"][k].items()},
        [choice for k in outside for choice in predictions[k]["team"]],
    )
    return {"trials": reports, "pairs": pairs, "signal": clears, "transfer": combined,
            "large": clears and any(p["arms"]["team"]["large"] for p in primary),
            **{k: all(p[k] for p in primary) for k in ("pooled", "shared", "beats_expert")}}


def grade(inputs: Row, studies: Row, vault: Row, sources: dict[str, Path]) -> Row:
    frozen.replay(inputs, studies)
    totals: Row = {}
    for name, (source, stage, _, _) in frozen.TRIALS.items():
        refs = answers.verified(sources[stage] / f"{source}-references.json",
                                studies[stage][source]["references"])
        records = inputs["trials"][name]
        expected = {row["id"]: row["options"] for row in records if "options" in row}
        check(refs.keys() == {r["id"] for r in records} and vault[name].keys() == expected.keys(),
              "Titles missing or from a different source")
        scores = {}
        for key, title_pair in vault[name].items():
            check(set(title_pair) == set(SIDES), "Expected two titles")
            options = {s: answer_scoring.evaluate(v, refs[key]) for s, v in title_pair.items()}
            check(all(v["prediction_sha256"] == expected[key][s] for s, v in options.items()),
                  "Changed option")
            scores[key] = options
        totals[name] = scores
    return {"lock": hash_value(inputs), "scores": totals}


def same_inputs(published: Row, local: Row) -> None:
    """A fresh run has new timing. Every other input, proposal and prediction must match."""
    check(hash_value({**published, "timing": local["timing"]}) == hash_value(local),
          "Different inputs, workflow plans or recipient choices")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    for key in frozen.SOURCES:
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    inputs = json.loads((RESULTS / "procedures.json").read_bytes())
    local = json.loads((args.local / "procedures.json").read_bytes())
    studies = frozen.controls()
    frozen.replay(local, studies)
    same_inputs(inputs, local)
    vault = json.loads((args.local / "local-titles.json").read_bytes())
    scores = grade(inputs, studies, vault, {k: getattr(args, k) for k in frozen.SOURCES})
    folder = fresh(args.out)
    save(folder / "procedure-scores.json", scores)
    print("Scored", folder.name)


if __name__ == "__main__":
    main()
