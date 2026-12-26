"""One-way run, isolated from evaluation. Only 'remote' sends the fictional D packets."""

import argparse
import platform
import subprocess
import sys
import time

from research.handoff import blind, packets

from . import custodian as custody
from . import pipeline as p
from . import transport
from .study import (
    AUTHOR,
    CAL,
    CALLS,
    HISTORY,
    LOCKS,
    POLICY,
    ROOT,
    RUN,
    SERVER,
    Row,
    digest,
    hashes,
    key,
    read,
    require,
    verify,
    write,
)

BASE = "42665a0da82f7a5c1e47128626d99d7d39251364"
SEALED_OUTPUTS = RUN / "outputs.json"


def freeze() -> None:
    require(not CALLS.exists() and not p.LEARNED.exists(), "Calls before seal")
    subprocess.run(["git", "diff", "--exit-code", BASE, "--", "research/handoff",
                    "docs/testing/v0.5.1/strong-plan.md"], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    require(all(digest(path) == d for path, d in LOCKS.items()), "Protocol/runtime mismatch")
    sizes = {**custody.examine(), **custody.histories()}
    inputs = [AUTHOR/"visible.json", AUTHOR/"author.json", custody.GOLD,
              custody.REVIEW/"initial.json", custody.REVIEW/"audit.json",
              CAL/"visible.json", CAL/"labels.json", CAL/"edit.json",
              CAL.parent/"cross_review.json", HISTORY/"logs.json", HISTORY/"events.json",
              custody.TRUTH, HISTORY/"overlap.json", HISTORY/"edit.json",
              HISTORY.parent/"overlap.json", HISTORY.parent/"records.psv",
              HISTORY.parent/"compose.py", HISTORY.parent/"revise.py",
              ROOT/"research/linked/README.md",
              POLICY/"writer-1.json", POLICY/"writer-2.json"]
    require(not read(CAL.parent/"cross_review.json")["duplicate_event_found"],
            "Cross-pool review pending")
    review = read(HISTORY/"overlap.json")
    require(not any(review[k] for k in ("duplicate_event_found", "local_template_risk",
                                        "duplicate_whole_case_template_found")),
            "Discovery overlap")
    inputs += sorted((ROOT/"research/linked").glob("*.py"))
    inputs += sorted(SERVER.parent.glob("*.dll"))
    inputs += sorted((ROOT/"research/handoff").glob("*.py"))
    inputs += sorted((ROOT/"research/handoff").glob("*.json"))
    for i in (1, 2):
        old = read(POLICY/f"writer-{i}.json")
        require(old["prompt"] == key(packets.writer(i)), "Old writer version changed")
    write(p.SEALED, {
        "base": BASE, "input_sha256": hashes(inputs), "pinned": hashes(list(LOCKS)),
        "sizes": sizes, "time_ns": time.time_ns(), "python": sys.version,
        "os": platform.platform(), "arm_D": blind.OPTIONS, "price": None,
        "price_reason": "No comparable internal tariff for CPU, Codex quota and human time.",
        "local": {"temperature": 0, "seed": 42, "threads": 6, "slots": 1, "cache": False,
                  "read_cap": 512, "write_cap": 4096, "read_ctx": 4096, "write_ctx": 8192},
        "order": "ascending sha256(key), single local slot and separate D stream",
        "budget": {"table": 2, "calibration": 20, "local": 250, "D": 50},
        "initial": [(j["key"], j["prompt"]) for j in p.initial()],
    })
    print("Input seal", digest(p.SEALED), sizes, flush=True)


def verify_inputs() -> None:
    spec = read(p.SEALED)
    verify(spec["input_sha256"])
    verify(spec["pinned"])
    require(spec["arm_D"] == blind.OPTIONS, "Remote options changed")
    require([[j["key"], j["prompt"]] for j in p.initial()] == spec["initial"], "Job mismatch")


def first() -> None:
    jobs = p.initial()
    transport.local(jobs[:2], writer=True)
    transport.local(jobs[2:])
    if not p.LEARNED.exists():
        p.learn()
    # Neither the search/profile functions nor the model receive the terminal keys or labels.
    if not p.READY.exists():
        p.prepare(read(AUTHOR/"visible.json"))
    print("Terminal input seal", digest(p.READY), flush=True)


def terminal() -> list[Row]:
    ready, learned = read(p.READY), read(p.LEARNED)
    p.gate(p.LEARNED, ready["learned"])
    p.gate(p.SCHEDULE, ready["terminal"])
    p.gate(p.SEALED, learned["frozen"])
    p.gate(p.CARDS, learned["cards"])
    verify(learned["initial"])
    batch = read(p.SCHEDULE)
    require(batch == p.schedule(read(AUTHOR/"visible.json"), read(p.CARDS)["cards"]),
            "Changed terminal packet")
    return batch


def seal_outputs(batch: list[Row], no_remote: bool = False) -> None:
    jobs = p.initial() + [j for j in batch if not no_remote or j["arm"] != "D"]
    files = [CALLS/(j["key"]+".json") for j in jobs]
    require(set(files) == set(CALLS.glob("*.json")), "Missing or excess outputs")
    threads = set()
    for job, path in zip(jobs, files, strict=True):
        r = read(path)
        require(p.matches(job, r) and r["ns"] > 0 and r["attempt"] in (1, 2), "Output mismatch")
        if job.get("arm") == "D":
            require(r["thread"] not in threads, "Remote thread was reused")
            threads.add(r["thread"])
        else:
            require(not r["usage"]["cached_input_tokens"], "Local cache hit")
    require(len(threads) == (0 if no_remote else 50), "Missing threads")
    for log in (RUN/"server").glob("*.log"):
        require(b"truncated = 1" not in log.read_bytes(), "Input truncation")
    write(SEALED_OUTPUTS, {"sha256": hashes(files), "ready": digest(p.READY),
                           "retries": hashes(sorted((RUN/"transport").glob("*.empty"))),
                           "time_ns": time.time_ns(), "remote": not no_remote})
    print("Output seal", digest(SEALED_OUTPUTS), len(files))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "initial", "local", "remote", "close"))
    cli.add_argument("--no-remote", action="store_true")
    cli.add_argument("--use-codex-quota", action="store_true")
    args = cli.parse_args()
    require(not SEALED_OUTPUTS.exists(), "Already closed")
    if args.stage == "freeze":
        freeze()
        return
    verify_inputs()
    if args.stage == "initial":
        first()
        return
    jobs = terminal()
    if args.stage == "local":
        transport.local([j for j in jobs if j["arm"] != "D"])
    elif args.stage == "remote":
        require(args.use_codex_quota, "Explicit opt-in required")
        transport.collect([j for j in jobs if j["arm"] == "D"], transport.codex_call, "D")
    else:
        seal_outputs(jobs, args.no_remote)


if __name__ == "__main__":
    main()
