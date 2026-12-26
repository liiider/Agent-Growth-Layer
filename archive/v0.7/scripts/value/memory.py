"""Read-only comparison after raw writes, against the public 12-rule corpus only."""

import argparse
import json
import os
import re
import time
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import httpx

from benchmark.local_models import fingerprint
from benchmark.protocol import canonical, check, hash_value, normalized
from scripts.value.decisions import BANK, Row, archived, public
from scripts.value.loopback import session


class Store(Protocol):
    def add(self, scope: str, correction: str, /) -> None: ...
    def search(self, scope: str, question: str, /) -> str: ...


class AuthenticatedMemory:
    """Keep the public adapter's storage and queries, with the session key on both clients."""

    def __init__(self, folder: Path, embedding: httpx.Client) -> None:
        base = str(embedding.base_url).rstrip("/")
        header = embedding.headers.get("Authorization", "")
        check(bool(re.fullmatch(r"http://127\.0\.0\.1:[1-9]\d{0,4}", base)
                   and re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", header)),
              "Expected authenticated loopback encoder")
        os.environ["MEM0_TELEMETRY"] = "False"
        os.environ["MEM0_DIR"] = str(folder.absolute())
        os.environ["NO_PROXY"] = "127.0.0.1,localhost"
        memory = import_module("mem0").Memory
        dims = len(embedding.post("/v1/embeddings", json={
            "model": "local", "input": ["dimensions"], "encoding_format": "float",
        }).raise_for_status().json()["data"][0]["embedding"])
        local = {"openai_base_url": base + "/v1", "model": "local",
                 "api_key": header.removeprefix("Bearer ")}
        self.engine = memory.from_config({
            "vector_store": {"provider": "qdrant", "config": {
                "path": str(folder / "vectors"), "embedding_model_dims": dims, "on_disk": True,
            }},
            "embedder": {"provider": "openai", "config": local.copy()},
            "llm": {"provider": "openai", "config": local.copy()},
            "history_db_path": str(folder / "history.db"),
        })

    def add(self, scope: str, correction: str) -> None:
        written = self.engine.add(correction, user_id=scope, infer=False)
        check(len(written["results"]) == 1, "Expected one raw Mem0 write")

    def search(self, scope: str, question: str) -> str:
        response = self.engine.search(question, user_id=scope, limit=1, rerank=False)
        hits = response["results"]
        return hits[0]["memory"] if hits else ""

    def close(self) -> None:
        self.engine.vector_store.client.close()


def runtime(root: Path, name: str) -> tuple[Path, Path]:
    meta = archived(name)["meta"]
    binary = root / "llama" / "llama-server.exe"
    dlls = {f.name: fingerprint(f) for f in binary.parent.glob("*.dll")}
    model = root / f"{name}.gguf"
    check(fingerprint(binary) == meta["runtime_sha256"], "Unexpected server")
    check(hash_value(dlls) == meta["libraries_sha256"], "Unexpected libraries")
    check(fingerprint(model) == meta["model_sha256"], "Unexpected model")
    return binary, model


def corpus(cases: list[Row]) -> dict[str, str]:
    return {c["id"]: c["correction"] for c in cases}


def _terms(text: str) -> set[str]:
    terms = normalized(text)
    return {terms[i:i+2] for i in range(len(terms) - 1)}


def word_match(task: str, documents: dict[str, str]) -> str | None:
    query = _terms(task)
    best, found = 0.0, None
    for key, body in sorted(documents.items()):
        terms = _terms(body)
        overlap = len(query & terms)
        if overlap and (score := 2 * overlap / (len(query) + len(terms))) > best:
            best, found = score, key
    return found


def _us(start: int) -> int:
    return max(1, (time.perf_counter_ns() - start) // 1000)


def lookup(cases: list[Row], memory: Store) -> Row:
    texts = corpus(cases)
    by_text = {value: key for key, value in texts.items()}
    check(len(texts) == len(by_text) == len(cases), "Duplicate documents")
    writes = {}
    for group in ("single", "joint"):
        start = time.perf_counter_ns()
        for key, body in texts.items():
            memory.add(key if group == "single" else "shared", body)
        writes[group] = _us(start)
    records = []
    for case in cases:
        for index, item in enumerate(case["probes"]):
            task = item["task"]
            row: Row = {"id": case["id"], "i": index}
            for name in ("single", "joint", "bigram"):
                start = time.perf_counter_ns()
                if name == "bigram":
                    key = word_match(task, texts)
                else:
                    answer = memory.search(case["id"] if name == "single" else "shared", task)
                    check(not answer or answer in by_text, "Unexpected memory")
                    key = by_text[answer] if answer else None
                row[name] = {"key": key, "us": _us(start)}
            records.append(row)
    return {"bank": hash_value(cases), "write_us": writes, "rows": records}


def verify(cases: list[Row], report: Row) -> Row:
    check(report["bank"] == hash_value(cases) == BANK, "Unrecognized public split")
    docs = corpus(cases)
    expected = {(c["id"], i): task["task"] for c in cases for i, task in enumerate(c["probes"])}
    result = {n: {"hit": 0, "miss": 0, "other": 0, "us": 0}
              for n in ("single", "joint", "bigram")}
    for row in report["rows"]:
        key = row["id"], row["i"]
        check(key in expected, "Duplicate or unknown question")
        task = expected.pop(key)
        for name, totals in result.items():
            picked, us = row[name]["key"], row[name]["us"]
            check((picked is None or picked in docs) and type(us) is int and us > 0,
                  "Memory reference or time invalid")
            if name == "single":
                check(picked is None or picked == key[0], "Incorrect scope")
            if name == "bigram":
                check(picked == word_match(task, docs), "Baseline changed")
            outcome = "miss" if picked is None else "hit" if picked == key[0] else "other"
            totals[outcome] += 1
            totals["us"] += us
    check(not expected, "Missing memory observations")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    parser.add_argument("--out", type=Path, default=Path("data/value-memory"))
    args = parser.parse_args()
    cases = public()
    binary, weights = runtime(args.runtime, "qwen")
    folder = args.out / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    packages = {pkg: version(pkg) for pkg in ("mem0ai", "qdrant-client")}
    check(packages == {"mem0ai": "1.0.11", "qdrant-client": "1.20.1"}, "Mem0 versions")
    with session(binary, weights, folder / "embedding.log", embed=True) as client:
        engine = AuthenticatedMemory(folder, client)
        try:
            data = lookup(cases, engine)
        finally:
            engine.close()
    data["versions"] = packages
    data["embedding"] = fingerprint(weights)
    data["summary"] = verify(cases, data)
    with (folder / "memory.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(canonical(data) + "\n")
    print(json.dumps(data["summary"]))


if __name__ == "__main__":
    main()
