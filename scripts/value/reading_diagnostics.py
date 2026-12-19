"""An independent source and candidate ceiling check on the fixed five excerpts."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.datasets import FILES, SAG, batches
from benchmark.protocol import canonical, check, hash_value
from scripts.value import answer_scoring as scoring
from scripts.value import answer_sources, answers, field_fit, field_spans, reading_scores
from scripts.value import reading_study as study
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.robust_study import baseline, save
from scripts.value.team import fresh


def check_source(
    actual: Row, published: Row, grades: Row, snippets: list[str], query: str,
    labels: list[str], previous: set[tuple[str, ...]],
) -> list[bool]:
    options = field_spans.options(query, snippets)
    check(len(options) == published["n"], "Candidate count mismatch")
    terms = {scoring.tokenize(x) for x in labels} - {(), ("unknown",)}
    shown = [scoring.tokenize(x) for x in snippets]
    present = {t for t in terms if any(field_spans.contains(s, t) for s in shown)}
    found = bool(terms & options.keys())
    good = bool(grades["team"] and grades["team"]["exact"])
    check(not good or found, "Candidate missing")
    for method in (*field_fit.METHODS, "expert"):
        if actual[method] is None:
            continue
        candidate = tuple(actual[method])
        check(any(field_spans.contains(s, candidate) for s in shown), "Unseen answer")
        check((candidate in terms) == grades[method]["exact"], "Wrong exact grade")
        if method != "expert":
            proposal = published[method]
            check(hash_value(candidate) == proposal["value"] and candidate in options
                  and sorted(options[candidate].documents) == proposal["source"],
                  "Source and proposed value do not agree")
            if method == "team":
                check((candidate in previous) == proposal["known"], "Incorrect novelty")
    return [bool(present - {("yes",), ("no",)}), found, good,
            bool(terms & previous), len(options) == field_spans.CAP]


def audit(base: Path, name: str, folder: Path, catalog: Row) -> Row:
    def read(kind: str) -> Row:
        return json.loads((folder / f"{name}-{kind}.json").read_bytes())

    sample, marks, raw = read("reading"), read("marks"), read("local")
    folds = reading_scores.validate(sample, marks, catalog["studies"][name])
    source = json.loads(study.BASELINE.read_bytes())["datasets"][name]
    entries = study.load_inputs(base, name, source)
    refs = answer_sources._answers(name, base)
    labels = {key: v for k, v in refs.items() if (key := answer_sources.identity(name, k)) in folds}
    plan = catalog["summary"][name]["selection"]
    check(study.grade(sample, raw, labels) == marks, "Wrong local values or grades")
    by_fold = {i: {scoring.tokenize(s) for key in labels if folds[key] in crossfit(i)[1]
                   for s in labels[key]} for i in range(len(plan))}
    rows = {}
    for docs, cases in batches(base, name):
        for row in cases:
            if row.skip:
                continue
            key = answer_sources.identity(name, row.id)
            q, fold = sample["samples"][key], folds[key]
            rank, e = plan[fold]["fixed"], entries[len(rows)]
            check(sample["keys"][len(rows)] == key and fold == e.fold, "Incorrect fold")
            snippets = [answer_sources.excerpt(row.question, docs[j], article=name in SAG)[0]
                        for j in e.pool.order[rank][:5]]
            request = {"question": row.question, "passages": {"S": snippets}}
            check(hash_value(answers.render(request, "S")) == q["prompt"], "Unpaired passage")
            rows[key] = check_source(raw[key], q, marks["scores"][key], snippets,
                                     row.question, labels[key], by_fold[fold])
    check(len(labels) == len(rows) == len(entries), "Incomplete results")
    return {"lock": hash_value(sample), "rows": rows}


def summary(record: Row, sample: Row, marks: Row) -> Row:
    check(record["lock"] == hash_value(sample)
          and record["rows"].keys() == sample["samples"].keys(), "Incorrect answer set")
    total = Counter()
    for key, flags in record["rows"].items():
        check(all(type(v) is bool for v in flags), "Wrong flag type")
        present, found, good, known, full = flags
        picked = marks["scores"][key]["team"]
        check(good == bool(picked and picked["exact"]) and (not good or found)
              and full == (sample["samples"][key]["n"] == field_spans.CAP),
              "Incorrect availability")
        total.update(dict(n=1, present=present, found=found, good=good, known=known,
                          unseen_correct=good and not known, full=full))
    return dict(total)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--source", choices=FILES, nargs="+")
    cli.add_argument("--local", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Audit", folder.name, flush=True)
    original = baseline()
    for name in args.source or FILES:
        data = audit(args.root, name, args.local, original)
        sample, marks = (json.loads((args.local / f"{name}-{k}.json").read_bytes())
                         for k in ("reading", "marks"))
        print(name, canonical(summary(data, sample, marks)), flush=True)
        save(folder / f"{name}-availability.json", data)


if __name__ == "__main__":
    main()
