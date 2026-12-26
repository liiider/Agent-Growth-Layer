"""Map SAG-Wiki protocol 2 search hints to optional details in a scoped AGL catalog."""

from collections.abc import Iterable
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from server.models.context import Asset, Version


class Passage(BaseModel):
    path: str
    heading: str | None = None
    content: str


class SagHits(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)
    protocol_version: Literal[2]
    results: list[Passage] = Field(max_length=100)

    def requested_details(self, catalog: Iterable[Version | Asset]) -> tuple[str, ...]:
        """Match one-paragraph guides. Never open a hit path or forward search text."""
        matches = {(hit.path, hit.heading, hit.content) for hit in self.results}
        keys: list[str] = []
        for row in catalog:
            if isinstance(row, Version) and row.withdrawn:
                continue
            item = row.asset if isinstance(row, Version) else row
            if item.kind != "knowledge" or not item.origin or not item.detail:
                continue
            if (f"./{item.origin}", item.title, item.detail) in matches:
                keys.append(item.key)
        # ContextRequest accepts at most 16 optional expansions. Required rules stay separate.
        return tuple(keys[:16])
