"""Small, append-only local files for the linked v1.0 study."""

import hashlib
import json
from pathlib import Path
from typing import Any

Row = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "data/linked-0c232fbc"
AUTHOR = RUN / "sealed/author"
CAL = RUN / "calibration/revised"
HISTORY = RUN / "discovery/revised"
CALLS = RUN / "calls"
PROTOCOL = ROOT / "research/handoff-protocol.md"
POLICY = ROOT / "data/policy-cf4598d65e56/calls"
SERVER = ROOT / "data/transfer-runtime/llama/llama-server.exe"
WEIGHTS = ROOT / "data/value-cdf8dc9413dc/qwen3-4b-instruct-2507-q4km.gguf"
LOCKS = {
    PROTOCOL: "0c232fbca9d417b78489baa0554be397a1ff1650ad9fdbb9908025cda2a2f48e",
    WEIGHTS: "2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e",
    SERVER: "5e1a9f59b820bff6b8a5a1b5269326ca1075b2b2b8e3c15753896c08b07567f1",
}


def require(flag: object, reason: str) -> None:
    if not flag:
        raise ValueError(reason)


def compact(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def key(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def write(path: Path, obj: Any) -> None:
    require(path.resolve().is_relative_to(RUN.resolve()), "Unexpected result path")
    path.parent.mkdir(exist_ok=True, parents=True)
    body = (compact(obj) + "\n").encode()
    with path.open("xb") as f:
        f.write(body)


def hashes(paths: list[Path]) -> dict[str, str]:
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in paths}


def verify(record: dict[str, str]) -> None:
    for name, expected in record.items():
        path = (ROOT / name).resolve()
        require(path.is_relative_to(ROOT) and digest(path) == expected, f"File changed: {name}")
