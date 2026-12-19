"""Validate the retained public SAG2 rankings. Never send a query to a third party."""

import hashlib
import json
import math
import urllib.request
from collections import Counter
from pathlib import Path
from statistics import fmean

from benchmark.datasets import Case
from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row

COMMIT = "bb7f82751ba1576219f9d9ebd021128603d130c3"
SNAPSHOTS = {
    "hotpotqa": (
        "results/benchmarks/hotpotqa/questions.jsonl",
        "e42c484ef1cc36fd8fde93e8b887332b1e022f2b836e22f1e7d3ac008d97eb4c",
    ),
    "musique": (
        "results/controls/sag2_h2/questions.jsonl",
        "115188cdaa38619352195533c09aa029929d337073f0d97f9f1da8d66121820f",
    ),
    "2wikimultihopqa": (
        "results/benchmarks/2wikimultihopqa/questions.jsonl",
        "ff0a8e6705491a8e10e581808b522be0a174ce3af3a9fbd64f6f4d96fe88b870",
    ),
}
EXPECTED = {
    "hotpotqa": (0.483, 0, 0.936, 0.876, 0.9845, 0.97, 0.99, 0.981),
    "2wikimultihopqa": (0.4355, 0, 0.855, 0.713, 0.9735, 0.929, 0.97425, 0.931),
    "musique": (0.343, 0, 0.62175, 0.32, 0.80675, 0.59, 0.8661666666666666, 0.695),
}
K = (1, 2, 5, 10)
FIELDS = tuple(f"{key}@{k}" for k in K for key in ("Recall", "AllEvidence"))


def load(folder: Path, name: str, *, download: bool = False) -> list[Row]:
    check(name in SNAPSHOTS, "Unknown context source")
    remote, checksum = SNAPSHOTS[name]
    path = folder / f"{name}.jsonl"
    fetch = download and not path.exists()
    if fetch:
        url = f"https://raw.githubusercontent.com/Zleap-AI/SAG-Benchmark/{COMMIT}/sag2/{remote}"
        with urllib.request.urlopen(url, timeout=90) as response:
            payload = response.read(16 << 20)
    else:
        payload = path.read_bytes()
    check(hashlib.sha256(payload).hexdigest() == checksum, "SAG2 file changed")
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(payload)
    return [json.loads(row) for row in payload.splitlines()]


def align(
    docs: list[str], cases: list[Case], rows: list[Row],
) -> tuple[dict[str, tuple[str, ...]], Row]:
    """Independently recount the official metrics. Return only the original document order."""
    raw = set(docs)
    normalized = Counter(" ".join(doc.split()) for doc in docs)
    expected = {c.id: {docs[i] for i in c.gold} for c in cases if not c.skip}
    check(len(rows) == len(cases) == len(expected) > 0, "Incomplete question set")
    columns: dict[str, list[float]] = {k: [] for k in FIELDS}
    ranks = {}
    spacing = 0
    for row in rows:
        key = row.get("dataset_sample_id", row.get("id", ""))
        check(key in expected and key not in ranks, "Different or repeated question")
        returned = tuple(row["retrieved_docs"])
        check(len(returned) == len(set(returned)) == 10, "Unexpected retrieval list")
        for doc in returned:
            if doc not in raw:
                check(normalized[" ".join(doc.split())] == 1, "Unknown passage")
                spacing += 1
        gold = expected[key]
        for k in K:
            count = len(gold.intersection(returned[:k]))
            columns[f"Recall@{k}"].append(count / len(gold))
            columns[f"AllEvidence@{k}"].append(float(count == len(gold)))
        check(
            {f"Recall@{k}" for k in K} <= row["metrics"].keys() <= columns.keys()
            and all(math.isclose(columns[f][-1], score, rel_tol=0, abs_tol=1e-12)
                    for f, score in row["metrics"].items()), "Different official grade",
        )
        ranks[key] = returned
    return ranks, {
        "n": len(ranks), "order": hash_value(ranks), "spacing": spacing,
        "metrics": {f: fmean(values) for f, values in columns.items()},
    }


def validate(name: str, report: Row) -> None:
    check(report["n"] == 1000 and report["spacing"] == (5 if name == "hotpotqa" else 0)
          and set(report["metrics"]) == set(FIELDS), "Unexpected official source")
    check(all(math.isclose(report["metrics"][k], n, abs_tol=1e-12, rel_tol=0)
              for k, n in zip(FIELDS, EXPECTED[name], strict=True)),
          "Official metrics differ")
