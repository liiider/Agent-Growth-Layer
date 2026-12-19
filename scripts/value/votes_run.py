"""Replay a development vote trial against verified frozen model calls."""

import argparse
from pathlib import Path

from benchmark.protocol import hash_value
from scripts.value.robust_study import save
from scripts.value.team import fresh
from scripts.value.verify import Checks
from scripts.value.votes import NAME, build


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sample", choices=NAME, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    reader = Checks()
    if args.sample == "memory":
        reader.positive()
    else:
        reader.projection()
    payload, _ = build(args.sample, reader.read)
    build(args.sample, reader.read, payload)
    folder = fresh(args.out)
    save(folder / f"votes-{args.sample}.json", payload)
    print("Votes", args.sample, folder.name, hash_value(payload))


if __name__ == "__main__":
    main()
