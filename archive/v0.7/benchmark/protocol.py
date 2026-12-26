"""Frozen evaluation contract. No model calls or AGL imports in this module."""

import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

Record = dict[str, Any]
HERE = Path(__file__).parent
DOMAINS = ("customer_support", "software_engineering", "enterprise_qa", "workflow")
CLAIMS = (
    "gain_min_5pp", "majority_rules_improve", "half_rules_stable",
    "exceptions_vs_seed", "exceptions_vs_raw", "reduce_same_errors",
    "transfer_improves", "net_same_error_repairs", "beat_raw", "beat_placebo",
)
RELEASE = "one-correction-2.1.1"
LIMIT = 1_000_000


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_value(value: Any) -> str:
    return sha(canonical(value).encode())


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def qualification(*, rules: int, net: int, wins: int, exception_delta: int,
                  exception_raw: int, repeats_avoided: int, stable_rules: int,
                  transfer_delta: int, net_repairs: int, net_raw: int,
                  net_placebo: int) -> dict[str, bool]:
    """One fixed model, 24 decisions per rule and arm. No rounded gate inputs."""
    check(rules > 0, "Empty population")
    return dict(zip(CLAIMS, (
        net * 100 >= 5 * 24 * rules, wins * 2 > rules, stable_rules * 2 >= rules,
        exception_delta >= 0, exception_raw >= 0, repeats_avoided > 0,
        transfer_delta > 0, net_repairs > 0, net_raw > 0, net_placebo > 0,
    ), strict=True))


def normalized(text: str) -> str:
    return "".join(x for x in unicodedata.normalize("NFKC", text).casefold() if x.isalnum())


def texts(case: Record) -> list[str]:
    return [case["initial"], case["correction"], *(p["task"] for p in case["probes"])]


def labels(case: Record) -> list[str]:
    return list(case["actions"].values()) + list(case["far_actions"].values())


def check_bank(cases: list[Record], per_domain: int, public: list[Record] | None = None) -> None:
    """Structural checks only. No private text in errors, filenames or logs."""
    public = public or []
    prior = {normalized(t) for c in public for t in texts(c)}
    prior_options = {normalized(x) for c in public for x in labels(c)}
    ids = {c["id"] for c in public}
    seen: set[str] = set()
    fields = {"id", "domain", "initial", "default", "target", "correction",
              "actions", "far_actions", "probes"}
    check(per_domain > 0 and Counter(c["domain"] for c in cases) ==
          Counter({k: per_domain for k in DOMAINS}), "Wrong domain balance")
    for c in cases:
        check(set(c) == fields and c["id"] not in ids
              and re.fullmatch(r"[a-z][a-z0-9_]{1,47}", c["id"]) is not None, "Rule ID")
        ids.add(c["id"])
        keys = c["actions"].keys()
        pair = {c["default"], c["target"]}
        check(len(keys) == 3 and keys == c["far_actions"].keys() and len(pair) == 2
              and pair <= keys and len(c["correction"]) <= 64, "Rule definition")
        check(len(c["probes"]) == 4, "Missing task")
        for start in (0, 2):
            block = c["probes"][start:start + 2]
            check({p["gold"] for p in block} == pair and
                  all(set(p) == {"gold", "task"} for p in block), "Unbalanced pair")
        strings = texts(c) + labels(c)
        check(all(type(s) is str and s == s.strip() and s.isprintable()
                  and normalized(s) and s[0] not in "=+-@" for s in strings), "Invalid text")
        options = {normalized(label) for label in labels(c)}
        check(len(options) == 6 and not options & prior_options, "Action overlap")
        for text in texts(c):
            norm = normalized(text)
            check(norm not in seen and norm not in prior, "Duplicate or leaked text")
            seen.add(norm)
            for prev in prior:
                overlap = SequenceMatcher(None, norm, prev, autojunk=False)
                if overlap.quick_ratio() >= 0.80:
                    check(overlap.ratio() < 0.80, "Near-duplicate across splits")
        for p in c["probes"]:
            check(not any(a in b or b in a for a, b in (
                (p["task"], c["initial"]), (p["task"], c["correction"])
            )), "Task appears in training material")


def seal(cases: list[Record], folder: Path, public: list[Record], *, per_domain: int) -> Record:
    """Custodian operation. Only the commitment returned here belongs in version control."""
    check_bank(cases, per_domain, public)
    body = canonical(cases).encode()
    check(len(body) < LIMIT, "Unexpected bank size")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("private.json", body, compress_type=zipfile.ZIP_DEFLATED)
    packed = buf.getvalue()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "sealed.zip").open("xb") as stream:
        stream.write(packed)
    return {"version": RELEASE, "archive_sha256": sha(packed), "bank_sha256": sha(body),
            "rules": len(cases), "tasks": 4 * len(cases), "per_domain": per_domain,
            "domains": list(DOMAINS), "split": "holdout", "public_sha256": hash_value(public)}


def take(folder: Path, meta: Record, confirmation: str, plan: Record) -> bytes:
    """Claim the one release attempt atomically before exposing any plaintext."""
    check(confirmation == meta["archive_sha256"] and meta["version"] == RELEASE, "Confirmation")
    packed = (folder / "sealed.zip").read_bytes()
    check(sha(packed) == meta["archive_sha256"], "Archive mismatch")
    with (folder / "opened.json").open("x", encoding="utf8") as stream:
        stream.write(canonical(plan | {"archive_sha256": confirmation}) + "\n")
    return packed


def unpack(packed: bytes, meta: Record, public: list[Record]) -> list[Record]:
    check(sha(packed) == meta["archive_sha256"] and hash_value(public) == meta["public_sha256"],
          "Wrong bank or reference set")
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        check(archive.namelist() == ["private.json"]
              and archive.infolist()[0].file_size < LIMIT, "Invalid package")
        body = archive.read("private.json")
    check(sha(body) == meta["bank_sha256"], "Bank mismatch")
    cases = json.loads(body)
    check(meta["rules"] == len(cases) and meta["tasks"] == 4 * len(cases), "Invalid counts")
    check_bank(cases, meta["per_domain"], public)
    return cases
