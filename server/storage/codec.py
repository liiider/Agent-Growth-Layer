"""Read early YAML-backed records and write interoperable JSON for new records."""

import json
from typing import Any

import yaml


def encode_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def decode_json(value: str) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return yaml.safe_load(value)
