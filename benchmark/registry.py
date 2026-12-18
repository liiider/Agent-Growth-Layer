"""Read-only pinned-file checks for scoring and offline public replay."""

import json
import re
from pathlib import Path

from benchmark.blind import reviewed_cases
from benchmark.protocol import HERE, RELEASE, Record, check, check_bank, hash_value, sha

SPEC = HERE / "standard.json"
LOCK = HERE / "freeze.json"
FILES = (
    "standard.json", "holdout.json", "protocol.py", "blind.py", "registry.py",
    "measure.py", "recount.py", "linkage.py", "calibration.py", "local_models.py", "transfer.py",
    "__init__.py", "memory_arm.py",
    "growth.py", "one_correction.json", "calibration.json",
)


def text_sha(path: Path) -> str:
    return sha(path.read_bytes().replace(b"\r\n", b"\n"))


def manifest() -> Record:
    paths = [HERE / name for name in FILES]
    paths.extend(p for p in (HERE / "review").rglob("*") if p.suffix in {".psv", ".csv", ".json"})
    return {"protocol": RELEASE,
            "files": {p.relative_to(HERE).as_posix(): text_sha(p) for p in sorted(paths)}}


def application() -> str:
    root = HERE.parent
    files = {"pyproject.toml": text_sha(root / "pyproject.toml")}
    for directory, pattern in (("server", "*.py"), ("sdk/python/agent_growth", "*.py"),
                               ("templates/seed_skills", "*.y*ml")):
        sources = list((root / directory).rglob(pattern))
        check(bool(sources), "Missing application inputs")
        files.update({p.relative_to(root).as_posix(): text_sha(p) for p in sources})
    return hash_value(files)


def locked() -> Record:
    pinned = json.loads(LOCK.read_text(encoding="utf8"))
    current = manifest()
    if pinned != current:
        changed = sorted(k for k in current["files"].keys() | pinned["files"].keys()
                         if current["files"].get(k) != pinned["files"].get(k))
        raise ValueError(f"Frozen files changed: {changed}")
    spec = json.loads(SPEC.read_text(encoding="utf8"))
    public = reviewed_cases()
    check_bank(public, spec["bank"]["development"]["per_domain"])
    meta = json.loads((HERE / "holdout.json").read_text(encoding="utf8"))
    check(spec["protocol"] == meta["version"] == RELEASE, "Protocol mismatch")
    check(meta["public_sha256"] == hash_value(public) and
          len(public) == spec["bank"]["development"]["rules"] and
          meta["split"] == "holdout" and meta["tasks"] == 4 * meta["rules"] and
          meta["rules"] == spec["bank"]["holdout"]["rules"] and
          meta["per_domain"] == spec["bank"]["holdout"]["per_domain"], "Bank mismatch")
    return spec


def identity(spec: Record, target: str, split: str, build: str) -> Record:
    check(split in ("development", "holdout"), "Unexpected cohort")
    check(re.fullmatch("[a-f0-9]{64}", build) is not None, "Bad application fingerprint")
    models = {m["id"]: m for m in spec["inference"]["models"]}
    check(target in models, "Unknown model")
    if split == "development":
        bank = hash_value(reviewed_cases())
    else:
        bank = json.loads((HERE / "holdout.json").read_text(encoding="utf8"))["bank_sha256"]
    return {"protocol": RELEASE, "split": split, "app_sha256": build, "bank_sha256": bank,
            "freeze_sha256": text_sha(LOCK), "target": target,
            "model_sha256": models[target]["sha256"],
            "libraries_sha256": spec["inference"]["libraries_sha256"],
            "runtime_sha256": spec["inference"]["server_sha256"]}
