"""Rebuild the local search projection of an existing AGL service database."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from server.storage.sqlite import rebuild_index


def rebuild_existing(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError("Specify an existing database file.")
    path = path.resolve()
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"skills", "experiences", "cognitions", "guidance_requests"} <= tables:
            raise ValueError("Expected an AGL database. Check the selected file.")
    return rebuild_index(f"sqlite:///{path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    try:
        result = rebuild_existing(args.database)
    except ValueError as error:
        parser.error(str(error))
    except (OSError, sqlite3.Error):
        parser.error("Cannot rebuild. Check database access and SQLite compatibility.")
    print(json.dumps(result))
    if not result["ready"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
