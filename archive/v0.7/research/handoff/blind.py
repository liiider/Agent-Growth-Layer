"""Optional metered run. Only the operator's explicitly authorized test packets leave the host."""

import argparse
import json
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from . import packets as p
from . import shop
from .kernel import Row

OPTIONS = [
    "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--no-subagents",
    "--ignore-user-config", "--sandbox", "read-only", "--disable", "apps", "--disable", "plugins",
    "--disable", "memories", "--disable", "shell_tool", "--disable", "unified_exec",
    "-c", "project_doc_max_bytes=0", "-c", 'web_search="disabled"',
    "-c", 'model_reasoning_effort="low"', "--model", p.MODEL, "-",
]


def schedule(index: Row) -> Iterator[tuple[str, str]]:
    for epoch in (1, 2):
        yield f"writer-{epoch}", p.writer(epoch)
        requests = {}
        for q in shop.orders():
            key = p.key(q, epoch)
            for arm in ("NMFI" if epoch == 1 else "MFI"):
                hits = index["hits"][key]["hits"] if arm == "M" else []
                requests[arm + "-" + key] = p.reader(q, epoch, arm, hits)
        for name in sorted(requests, key=p.digest):
            yield name, requests[name]


def capture(stdout: bytes) -> Row:
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    if [e["type"] for e in events] != [
        "thread.started", "turn.started", "item.completed", "turn.completed",
    ] or events[2]["item"]["type"] != "agent_message" or not events[0].get("thread_id"):
        raise ValueError("Expected one thread, one turn, one answer and no tool events.")
    usage = events[-1].get("usage") or {}
    if (not 0 <= usage.get("cached_input_tokens", -1) <= usage.get("input_tokens", -1)
            or usage.get("output_tokens", 0) <= 0):
        raise ValueError("Missing token counters.")
    return {"thread": p.digest(events[0]["thread_id"]), "usage": usage,
            "answer": events[2]["item"]["text"]}


def describe(key: str, prompt: str) -> Row:
    return dict(key=key, prompt=p.digest(prompt), size=len(prompt.encode()),
                options=p.digest(p.compact(OPTIONS)))


def run(index: Row, folder: Path) -> None:
    binary = shutil.which("codex")
    if not binary:
        raise FileNotFoundError("Codex CLI required for an authorized fresh run.")
    folder.mkdir(exist_ok=True)
    empty = folder / "empty"
    empty.mkdir(exist_ok=True)
    completed = set()
    for i, (key, prompt) in enumerate(schedule(index), 1):
        meta = describe(key, prompt)
        path = folder / (key + ".json")
        if path.with_suffix(".unverified").exists():
            raise ValueError("Review the previous event stream before another call.")
        if path.exists():
            result = json.loads(path.read_bytes())
            if not meta.items() <= result.items():
                raise ValueError("Existing request changed.")
        else:
            if any(empty.iterdir()):
                raise ValueError("Expected an empty child workspace.")
            start = perf_counter_ns()
            child = subprocess.run(
                [binary, *OPTIONS], cwd=empty, input=prompt.encode(), capture_output=True,
                timeout=300,
            )
            elapsed = perf_counter_ns() - start
            if child.returncode:
                raise RuntimeError(f"CLI exited {child.returncode} at {key}.")
            try:
                result = {**meta, **capture(child.stdout), "ns": elapsed}
            except (KeyError, ValueError, TypeError):
                with path.with_suffix(".unverified").open("xb") as f:
                    f.write(child.stdout)
                raise
            with path.open("x", encoding="utf8") as output:
                output.write(p.compact(result) + "\n")
            print("Completed", i, key, flush=True)
        if result["thread"] in completed:
            raise ValueError("A thread was reused.")
        completed.add(result["thread"])
    print("Distinct child threads", len(completed))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--index", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--use-codex-quota", action="store_true", required=True)
    args = cli.parse_args()
    run(json.loads(args.index.read_bytes()), args.out)
