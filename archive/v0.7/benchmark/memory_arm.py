"""Optional isolated Mem0 OSS comparison. Use only inside the study process."""

import os
from importlib import import_module
from pathlib import Path
from uuid import uuid4

import httpx


class LocalMemory:
    def __init__(self, folder: Path, embedding: httpx.Client):
        os.environ["MEM0_TELEMETRY"] = "False"
        os.environ["MEM0_DIR"] = str(folder.resolve())
        os.environ["NO_PROXY"] = "127.0.0.1,localhost"
        memory = import_module("mem0").Memory
        url = str(embedding.base_url).rstrip("/") + "/v1"
        dims = len(embedding.post("/v1/embeddings", json={
            "model": "local", "input": ["dimensions"], "encoding_format": "float",
        }).raise_for_status().json()["data"][0]["embedding"])
        endpoint = {"openai_base_url": url, "model": "local", "api_key": uuid4().hex}
        self.engine = memory.from_config({
            "vector_store": {"provider": "qdrant", "config": {
                "path": str(folder / "vectors"), "embedding_model_dims": dims, "on_disk": True,
            }},
            "embedder": {"provider": "openai", "config": endpoint.copy()},
            "llm": {"provider": "openai", "config": endpoint.copy()},
            "history_db_path": str(folder / "history.db"),
        })

    def add(self, scope: str, correction: str) -> None:
        result = self.engine.add(correction, user_id=scope, infer=False)
        if len(result["results"]) != 1:
            raise RuntimeError("Expected one raw Mem0 write")

    def search(self, scope: str, question: str) -> str:
        result = self.engine.search(question, user_id=scope, limit=1, rerank=False)
        hits = result["results"]
        return hits[0]["memory"] if hits else ""

    def close(self) -> None:
        self.engine.vector_store.client.close()
