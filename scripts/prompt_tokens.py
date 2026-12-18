"""Measure rendered guidance with a local tokenizer after the timed retrieval run."""

import argparse
import hashlib
import json
import math
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

from benchmark.local_models import fingerprint, server
from scripts.retrieval_scale import SCOPE, STRATEGIES, Strategy, _config
from server.core.guidance_builder import GuidanceBuilder
from server.core.prompt import Guidance
from server.models.guidance import GuidanceRequest

Record = dict[str, Any]


def summarize(rows: list[Record]) -> Record:
    if not rows or any(
        type(row[k]) is not int or row[k] < 1 for row in rows for k in ("tokens", "estimated")
    ):
        raise ValueError("Expected a positive integer for every token count.")
    values = sorted(row["tokens"] for row in rows)
    return {
        "samples": len(rows),
        "min": values[0],
        "p50": values[math.ceil(len(rows) / 2) - 1],
        "p95": values[math.ceil(len(rows) * 0.95) - 1],
        "max": values[-1],
        "over_2048": sum(n > 2048 for n in values),
        "estimate_over_2048": sum(row["estimated"] > 2048 for row in rows),
    }


def _render(path: Path, strategy: Strategy, rows: list[Record]) -> Iterator[tuple[str, str]]:
    builder = GuidanceBuilder(_config(path, strategy))
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        for i, row in enumerate(rows):
            text = row.get("query", row.get("message"))
            request = GuidanceRequest.model_validate(
                {
                    **SCOPE,
                    "context": {"message": text} if text else {},
                    "risk_level": row.get("risk_level", "medium"),
                }
            )
            response, details = builder.build(db, request)
            prompt = Guidance.from_response(response.model_dump()).to_prompt()
            actual = [r.id for r in response.rules if r.layer != "seed"]
            if "targets" in row:
                same = row["ids"] == actual and row["tokens"] == details["estimated_tokens"]
            else:
                same = (
                    row["verified"] + row["candidates"] == actual
                    and row["seeds"] == [r.id for r in response.rules if r.layer == "seed"]
                    and len(prompt.encode()) == row["prompt_bytes"]
                )
            if not same:
                raise ValueError("Prompt evidence differs from the timed run.")
            yield row.get("case", str(i)), prompt


def prompts(directory: Path, report: Record) -> Iterator[tuple[str, str, str]]:
    if report["protocol"] != "scope-bm25-v1" or [s["size"] for s in report["scales"]] != [
        1000,
        10000,
    ]:
        raise ValueError("Expected a complete retrieval_scale report.")
    for strategy in STRATEGIES:
        sources = {"refund": report["refund"][strategy]["rows"]}
        for scale in report["scales"]:
            sources[f"size-{scale['size']}"] = scale["results"][strategy]["rows"]
        for key, rows in sources.items():
            if len(rows) != (9 if key == "refund" else 22):
                raise ValueError("Missing a retrieval probe.")
            for case, prompt in _render(directory / f"{key}.db", strategy, rows):
                yield f"{key}/{strategy}", case, prompt


def measure(directory: Path, binary: Path, weights: Path) -> Record:
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    groups: dict[str, list[Record]] = {}
    cache: dict[str, int] = {}
    log = directory / f"tokenizer-{uuid4().hex}.log"
    with server(binary, weights, log) as client:
        for group, case, prompt in prompts(directory, report):
            digest = hashlib.sha256(prompt.encode()).hexdigest()
            if digest not in cache:
                result = (
                    client.post(
                        "/tokenize",
                        json={"content": prompt, "add_special": False, "parse_special": False},
                    )
                    .raise_for_status()
                    .json()["tokens"]
                )
                if not isinstance(result, list) or not all(type(t) is int for t in result):
                    raise ValueError("Unexpected tokenizer response.")
                cache[digest] = len(result)
            groups.setdefault(group, []).append(
                {
                    "case": case,
                    "prompt_sha256": digest,
                    "estimated": math.ceil(len(prompt.encode()) / 3),
                    "tokens": cache[digest],
                }
            )
    return {
        "protocol": "guidance-only-v1",
        "server_sha256": fingerprint(binary),
        "weights_sha256": fingerprint(weights),
        "tokenizer_calls": len(cache),
        "rows": groups,
        "summary": {key: summarize(rows) for key, rows in groups.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Generated directory from retrieval_scale")
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report path.")
    result = measure(args.directory, args.server, args.weights)
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(json.dumps(result["summary"]))


if __name__ == "__main__":
    main()
