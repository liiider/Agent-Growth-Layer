"""Strict, deterministic short-answer scoring. No generative judge and no answer repair."""

import re
import unicodedata
from collections import Counter
from statistics import fmean, median

from benchmark.protocol import check, hash_value
from scripts.value.answer_sources import ARM_ORDER
from scripts.value.decisions import Row

COUNTERS = ("elapsed_us", "input_tokens", "output_tokens", "passages")
DIGESTS = ("answer_sha256", "prompt_sha256", "prediction_sha256", "reference_sha256")


def tokenize(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).lower()
    return tuple(t for t in re.findall(r"[^\W_]+", normalized) if t not in {"a", "the", "an"})


def _f1(row: Row) -> float:
    return 2 * row["overlap"] / max(1, row["prediction"] + row["reference"])


def evaluate(answer: str, references: list[str]) -> Row:
    check(bool(references) and all(isinstance(s, str) for s in references),
          "Missing reference")
    predicted = tokenize(answer)
    if predicted == ("unknown",):
        predicted = ()
    tally = Counter(predicted)

    def compare(text: str) -> Row:
        expected = tokenize(text)
        return {
            "prediction": len(predicted), "reference": len(expected),
            "overlap": (tally & Counter(expected)).total(), "abstained": not predicted,
            "exact": bool(predicted) and predicted == expected,
            "answer_sha256": hash_value(answer), "prediction_sha256": hash_value(predicted),
            "reference_sha256": hash_value(expected),
        }

    return max((compare(ref) for ref in references), key=lambda row: (_f1(row), row["exact"]))


def verify_grade(row: Row) -> None:
    check(all(type(row[k]) is int and row[k] >= 0 for k in (
        "overlap", "prediction", "reference",
    )), "Invalid count")
    check(all(re.fullmatch(r"[a-f0-9]{64}", row[key]) for key in DIGESTS
              if key != "prompt_sha256"), "Invalid hash")
    same = row["prediction_sha256"] == row["reference_sha256"]
    check(row["overlap"] <= min(row["prediction"], row["reference"])
          and row["abstained"] is (row["prediction"] == 0)
          and row["abstained"] is (row["prediction_sha256"] == hash_value(()))
          and row["exact"] is (not row["abstained"] and same)
          and (not same or row["overlap"] == row["prediction"] == row["reference"]),
          "Inconsistent grading counts")


def verify(row: Row, *, with_clips: bool = True) -> None:
    verify_grade(row)
    check(all(type(row[k]) is int and row[k] >= 0 for k in COUNTERS), "Invalid count")
    check(bool(re.fullmatch(r"[a-f0-9]{64}", row["prompt_sha256"])), "Invalid hash")
    if with_clips:
        check(type(row["clipped"]) is int and 0 <= row["clipped"] <= row["passages"],
              "Invalid clipping count")
    check(row["elapsed_us"] > 0 and 0 < row["input_tokens"] <= 4096 - row["output_tokens"]
          and row["output_tokens"] <= 32 and row["finish"] in ("stop", "length")
          and (row["finish"] != "length" or row["output_tokens"] == 32)
          and row["passages"] <= (0 if row["arm"] == "A" else 5),
          "Invalid measurement")


def qualify(arms: Row) -> bool:
    team = arms["T"]
    return (team["em"] + 1e-12 >= arms["R"]["em"] + 0.10
            and team["em"] + 1e-12 >= arms["S"]["em"] + 0.05
            and team["f1"] >= arms["S"]["f1"]
            and team["em"] + 1e-12 >= arms["P"]["em"] + 0.02)


def ordering(item_id: str) -> list[str]:
    return sorted(ARM_ORDER, key=lambda arm: hash_value(["paired-short-v1", item_id, arm]))


def summarize(rows: list[Row], *, with_clips: bool = True) -> Row:
    return {
        "exact": sum(r["exact"] for r in rows), "em": fmean(r["exact"] for r in rows),
        "f1": fmean(map(_f1, rows)), "abstained": sum(r["abstained"] for r in rows),
        "no_answer": fmean(r["abstained"] for r in rows),
        "truncated": sum(r["finish"] == "length" for r in rows),
        "median_us": median(r["elapsed_us"] for r in rows),
        **({"clipped": sum(r["clipped"] for r in rows)} if with_clips else {}),
        **{k: sum(r[k] for r in rows) for k in COUNTERS},
    }


def paired_changes(rows: list[Row], team: list[Row]) -> Row:
    paired = list(zip(rows, team, strict=True))
    return {
        "gained": sum(n["exact"] and not old["exact"] for old, n in paired),
        "lost": sum(old["exact"] and not n["exact"] for old, n in paired),
        "same_input": sum(o["prompt_sha256"] == n["prompt_sha256"] for o, n in paired),
        "unstable": sum(o["prompt_sha256"] == n["prompt_sha256"]
                        and o["answer_sha256"] != n["answer_sha256"] for o, n in paired),
        "f1_gained": sum(_f1(n) > _f1(o) for o, n in paired),
        "f1_lost": sum(_f1(n) < _f1(o) for o, n in paired),
    }


def scores(graded: list[Row], ids: list[str]) -> Row:
    check(len(graded) == len(ids) * len(ARM_ORDER) > 0 and len(ids) == len(set(ids)),
          "Missing paired short answers")
    groups: dict[str, list[Row]] = {arm: [] for arm in ARM_ORDER}
    expected = [(key, arm) for key in ids for arm in ordering(key)]
    for row, (key, arm) in zip(graded, expected, strict=True):
        check(row["id"] == key and row["arm"] == arm, "Unpaired short answer")
        verify(row)
        groups[arm].append(row)
    arms = {name: summarize(rows) for name, rows in groups.items()}
    return {"n": len(ids), "arms": arms, "strong": qualify(arms),
            "vs": {name: paired_changes(rows, groups["T"]) for name, rows in groups.items()
                   if name != "T"}}
