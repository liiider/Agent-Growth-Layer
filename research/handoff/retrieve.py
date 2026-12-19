"""One local raw Mem0 collection per active revision and business line."""

import argparse
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

from scripts.value.encoder import encoder
from scripts.value.memory import AuthenticatedMemory
from scripts.value.semantic import BGE

from . import packets as p
from . import shop


def retrieve(path: Path, runtime: Path, weights: Path) -> None:
    packages = {k: version(k) for k in ("mem0ai", "qdrant-client")}
    if packages != {"mem0ai": "1.0.11", "qdrant-client": "1.20.1"}:
        raise ValueError("Check frozen dependencies.")
    path.mkdir()
    hits, writes = {}, {}
    start = perf_counter_ns()
    with encoder(runtime, weights, path, BGE) as client:
        memory = AuthenticatedMemory(path, client)
        try:
            opened = perf_counter_ns()
            for epoch in (1, 2):
                for topic in shop.topics():
                    scope = f"desk-{epoch}-{topic}"
                    docs = p.documents(topic, epoch)
                    inverse = {v: k for k, v in docs.items()}
                    begin = perf_counter_ns()
                    for doc in docs.values():
                        memory.add(scope, doc)
                    writes[scope] = perf_counter_ns() - begin
                    for q in shop.orders():
                        if q["topic"] != topic:
                            continue
                        begin = perf_counter_ns()
                        result = memory.engine.search(
                            p.query(q), user_id=scope, limit=3, rerank=False,
                        )["results"]
                        used = perf_counter_ns() - begin
                        if not result or any(r["user_id"] != scope for r in result):
                            raise ValueError("Unexpected active collection.")
                        keys = [inverse[r["memory"]] for r in result]
                        p.reader(q, epoch, "M", keys)
                        hits[p.key(q, epoch)] = {"hits": keys, "ns": used}
        finally:
            memory.close()
    output = dict(hits=hits, writes_ns=writes, startup_ns=opened - start, encoder=BGE,
                  versions=packages, total_ns=perf_counter_ns() - start)
    with (path / "index.json").open("x", encoding="utf8") as f:
        f.write(p.compact(output) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--runtime", type=Path, required=True)
    cli.add_argument("--bge", type=Path, required=True)
    args = cli.parse_args()
    retrieve(args.out, args.runtime, args.bge)
