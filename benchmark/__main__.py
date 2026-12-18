"""Run python -m benchmark --help from the project root."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .datasets import FILES, batches, verify
from .retrieval import evaluate

ROOT = Path(__file__).resolve().parents[1] / "data" / "benchmarks"


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline BM25 evidence retrieval, no LLM.")
    parser.add_argument("--dataset", choices=["all", *FILES], default="all")
    parser.add_argument("--download", action="store_true", help="Fetch missing files only")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--limit", type=int, default=10, help="First N per dataset (default 10)")
    size.add_argument("--full", action="store_true", help="Evaluate every question")
    parser.add_argument("--output", type=Path, help="New JSON report path, never overwritten")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.output and args.output.exists():
        parser.error("Choose a new report path; the requested file already exists")
    limit = None if args.full else args.limit
    results = {}
    try:
        for name in FILES if args.dataset == "all" else [args.dataset]:
            hashes = verify(ROOT, name, args.download)
            result = evaluate(batches(ROOT, name), limit)
            summary = {k: v for k, v in result.items() if k not in ("cases", "by_category")}
            print(name, json.dumps(summary), flush=True)
            results[name] = {"sha256": hashes, **result}
        if args.output:
            report = {
                "method": "sqlite-fts5-bm25-v1",
                "sqlite": sqlite3.sqlite_version,
                "limit": limit,
                "datasets": results,
            }
            with args.output.open("x", encoding="utf8") as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
