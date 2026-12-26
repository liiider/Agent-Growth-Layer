"""Paired LoCoMo calls. Treat complete calendar dates as a separate sensitivity measure."""

import argparse
import json
import re
from collections.abc import Iterator
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import answers, time_study
from scripts.value.answer_scoring import paired_changes, summarize, verify
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import fresh
from scripts.value.time_study import ARMS, NAME, RESERVED, calendar_day

FORMAT = " For dates use day month year order. Return only parts supported by the evidence."
RULE = (
    " Distinguish message time from event time. Resolve relative days using each message's"
    " own recorded time when justified. A plan is not proof that an event happened."
)
META = {"protocol": "time-answer-1", "generation": answers.META,
        "format": FORMAT, "rule": RULE, "shift_days": 7}


def ordering(key: str) -> list[str]:
    return sorted(ARMS, key=lambda arm: hash_value([META["protocol"], key, arm]))


def schedule(items: list[Row]) -> Iterator[answers.Request]:
    for item in items:
        for arm in ordering(item["id"]):
            check(len(item["passages"][arm]) <= 5, "Unexpected document count")
            prompt = answers.render(item, arm)
            if arm in "HDWSP":
                prompt[0]["content"] += FORMAT
            if arm in "DWSP":
                prompt[0]["content"] += RULE
            yield (item["id"], arm), prompt


def day_digest(value: str) -> str | None:
    parsed = calendar_day(value)
    return hash_value(parsed.isoformat()) if parsed else None


def grade(items: list[Row], calls: list[Row], refs: dict[str, list[str]]) -> list[Row]:
    index = {item["id"]: item for item in items}
    check(len(index) == len(items) and index.keys() == refs.keys(), "Missing or duplicate item")
    rows = []
    for request, call in zip(schedule(items), calls, strict=True):
        key, arm = request[0]
        item = index[key]
        expected, = refs[key]
        rows.append({
            **answers.mark(request, call, refs), "day_prediction": day_digest(call["reply"]),
            "day_reference": day_digest(expected), "clipped": item["clipped"][arm],
            "passages": len(item["passages"][arm]),
        })
    return rows


def _matches(row: Row) -> bool:
    return row["exact"] or (row["day_reference"] is not None
                            and row["day_prediction"] == row["day_reference"])


def _stats(rows: list[Row]) -> Row:
    return {**summarize(rows), "date_exact": sum(_matches(r) for r in rows),
            "full_dates": sum(r["day_reference"] is not None for r in rows)}


def _compare(groups: Row, links: list[Row], select_when: bool) -> Row:
    indices = [i for i, item in enumerate(links) if item["when"] is select_when]
    check(bool(indices), "Missing comparison group")
    subsets = {k: [rows[i] for i in indices] for k, rows in groups.items()}
    scores = {k: _stats(v) for k, v in subsets.items()}
    versus = {}
    for arm in ARMS.replace("D", ""):
        pairs = list(zip(subsets[arm], subsets["D"], strict=True))
        changes = paired_changes(subsets[arm], subsets["D"])
        by_chat = [sum(b["exact"] - a["exact"] for (a, b), i in zip(pairs, indices, strict=True)
                       if links[i]["group"] == chat) for chat in range(10) if chat not in RESERVED]
        versus[arm] = {**changes, "net": by_chat, "wins": sum(v > 0 for v in by_chat),
                       "double_harm": changes["gained"] - 2 * changes["lost"]}
    return {"n": len(indices), "arms": scores, "vs": versus}


def qualifies(report: Row) -> bool:
    scores, vs = report["arms"], report["vs"]
    d = scores["D"]
    return (
        d["em"] + 1e-12 >= scores["T"]["em"] + 0.10
        and d["em"] + 1e-12 >= scores["W"]["em"] + 0.05 and d["f1"] > scores["W"]["f1"]
        and vs["H"]["wins"] >= 5
        and all(d["em"] + 1e-12 >= scores[k]["em"] + 0.05
                and d["f1"] + 1e-12 >= scores[k]["f1"] + 0.03
                and d["date_exact"] > scores[k]["date_exact"]
                and vs[k]["double_harm"] >= 0 for k in "RH")
    )


def measure(rows: list[Row], links: list[Row]) -> Row:
    check(len({r["id"] for r in links}) == len(links) > 0, "Repeated question")
    groups: dict[str, list[Row]] = {k: [] for k in ARMS}
    expected = [(r["id"], a) for r in links for a in ordering(r["id"])]
    for row, pair in zip(rows, expected, strict=True):
        verify(row)
        check(pair == (row["id"], row["arm"]) and all(
            row[k] is None or re.fullmatch("[a-f0-9]{64}", row[k])
            for k in ("day_prediction", "day_reference")
        ), "Wrong arm or calendar digest")
        groups[row["arm"]].append(row)
    routed = []
    for i, link in enumerate(links):
        check(type(link["when"]) is bool and link["group"] in range(10)
              and link["group"] not in RESERVED, "Invalid recipient")
        check(all(len({groups[k][i][field] for k in ARMS}) == 1
                  for field in ("reference_sha256", "day_reference", "reference")),
              "Reference changed")
        check(all(len({groups[k][i][field] for k in "TRHDW"}) == 1
                  for field in ("passages", "clipped")), "Team context changed")
        routed.append(groups["D" if link["when"] else "T"][i])

    when = _compare(groups, links, True)
    other = _compare(groups, links, False)
    a, b = when["arms"], other["arms"]
    return {
        "calls": len(rows), "when": when, "other": other, "routed": _stats(routed),
        "procedure": qualifies(when),
        "team": all(a["D"]["em"] + 1e-12 >= a[k]["em"] + 0.05
                    and a["D"]["f1"] >= a[k]["f1"] for k in "PS"),
        "ordinary": all(b["D"][m] + 0.01 + 1e-12 >= b[k][m] for m in ("em", "f1") for k in "TR"),
    }


def replay(trial: Row, study: Row) -> Row:
    check(trial["source"] == NAME and trial["meta"] == META and trial["study"] == hash_value(study),
          "Wrong timestamps or model")
    return measure(trial["rows"], study["studies"][NAME]["links"])


def run(inputs: Path, out: Path, runtime: Path, weights: Path, study: Row) -> None:
    folder = fresh(out / NAME)
    print("Capture", folder.name, flush=True)
    lock = study["studies"][NAME]
    items = answers.verified(inputs / f"{NAME}-inputs.json", lock["inputs"])
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        answers.record(schedule(items), lambda p: answers.complete(client, p), stream)
    refs = answers.verified(inputs / f"{NAME}-references.json", lock["references"])
    with journal.open(encoding="utf8") as trace:
        calls = [json.loads(line) for line in trace]
    payload = {"source": NAME, "meta": META, "study": hash_value(study),
               "rows": grade(items, calls, refs)}
    payload["summary"] = replay(payload, study)
    save(folder / f"{NAME}-time.json", payload)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", choices=(NAME,), default=NAME)
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--weights", type=Path, required=True)
    args = cli.parse_args()
    study = json.loads((RESULTS / "time.json").read_bytes())
    check(study["summary"] == time_study.replay(study, *time_study.sources()),
          "Unexpected time sample")
    run(args.inputs, args.out, args.runtime, args.weights, study)
    print(NAME, "time study complete", flush=True)


if __name__ == "__main__":
    main()
