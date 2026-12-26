"""Batch source validation against current scope, revocation and evidence records."""

import sqlite3
from typing import Any

import yaml

from server.core.eligibility import Scope, source_allowed
from server.storage.sqlite import decode_json

_SOURCE_QUERY = """
    SELECT c.*, x.risk_level AS origin_risk, x.metadata AS origin_metadata,
      x.execution_refs AS origin_executions,
      (x.agent_id=c.agent_id AND x.domain=c.domain AND x.intent=c.intent) AS same_origin,
      EXISTS (SELECT 1 FROM cognitions p WHERE p.experience_id=c.experience_id
              AND p.status='quarantined') AS quarantined_origin,
      EXISTS (SELECT 1 FROM cognitions p JOIN skill_sources s ON s.cognition_id=p.id
              WHERE p.experience_id=c.experience_id) AS governed
    FROM cognitions c JOIN experiences x ON x.id=c.experience_id
    WHERE x.agent_id=? AND x.domain=? AND x.intent=? AND c.id IN ({marks})
"""


def eligible_sources(
    db: sqlite3.Connection, keys: list[str], scope: Scope, *,
    candidate: bool = False, for_prompt: bool = False,
) -> dict[str, dict[str, Any]]:
    eligible = {}
    for start in range(0, len(keys), 400):
        part = keys[start : start + 400]
        sql = _SOURCE_QUERY.format(marks=",".join("?" for _ in part))
        for row in db.execute(sql, (*scope, *part)):
            try:
                refs = decode_json(row["evidence_refs"])
                if candidate or for_prompt:
                    metadata = decode_json(row["origin_metadata"])
                    if not isinstance(metadata, dict) or (
                        {"agl_standard", "agl_confirmation"} & metadata.keys()
                    ):
                        continue
            except (ValueError, yaml.YAMLError):
                continue
            if isinstance(refs, list) and source_allowed(
                dict(row), scope, refs, candidate=candidate
            ):
                eligible[row["id"]] = {**dict(row), "evidence_refs": refs}
    return eligible
