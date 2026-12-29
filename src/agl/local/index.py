"""Private lexical vectors for OpenViking's directory metadata, without a model download."""

import math
import secrets
import unicodedata
import zlib
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

DIMENSION = 512
MODEL = "agl-character-bigrams"


def vector(text: str) -> list[float]:
    """L2-normalized counts of character pairs. These are not semantic embeddings."""
    value = " " + unicodedata.normalize("NFKC", text).casefold().strip() + " "
    result = [0.0] * DIMENSION
    for i in range(len(value) - 1):
        slot = zlib.crc32(value[i : i + 2].encode()) % DIMENSION
        result[slot] += 1
    norm = math.sqrt(sum(x * x for x in result))
    return [x / norm for x in result]


class Texts(BaseModel):
    model: str
    input: str | list[str] = Field(max_length=65536)


def index_app(key: str) -> FastAPI:
    app = FastAPI(openapi_url=None)

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"healthy": True}

    @app.post("/v1/embeddings")
    def embed(body: Texts, authorization: str = Header(default="")) -> dict[str, Any]:
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + key).encode()):
            raise HTTPException(401)
        texts = [body.input] if isinstance(body.input, str) else body.input
        if body.model != MODEL or not 1 <= len(texts) <= 128 or sum(map(len, texts)) > 65536:
            raise HTTPException(400)
        return {
            "object": "list",
            "model": MODEL,
            "data": [
                {"object": "embedding", "index": i, "embedding": vector(text)}
                for i, text in enumerate(texts)
            ],
        }

    return app
