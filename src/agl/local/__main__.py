"""Private entry points for the local Compose bundle."""

import argparse
import json
import os
import sys
from pathlib import Path

import httpx
import uvicorn
from openviking_sdk import OpenVikingError

from ..config import Problem
from .bootstrap import COLLECTOR, DATA, Account, collector_key, credentials, provision

TICKETS = Path("/tmp")
ORIGIN = "http://127.0.0.1:8767"


def run(command: str) -> None:
    if command == "index":
        from .index import index_app

        config = credentials(DATA)
        uvicorn.run(
            index_app(config["embedding"]["dense"]["api_key"]),
            host="127.0.0.1",
            port=1934,
            access_log=False,
            proxy_headers=False,
        )
    elif command == "provision":
        config = json.loads(Path("/bootstrap/ov.conf").read_bytes())
        provision(DATA, config["server"]["root_api_key"], os.getenv("AGL_LOCAL_USER", ""))
    elif command == "open":
        from .access import Launch

        print(ORIGIN + "/#open=" + Launch(TICKETS).issue())
    else:
        from ..server.app import create_app
        from .access import LocalAccess

        account = Account.model_validate_json((DATA / "account.json").read_bytes())
        os.environ["AGL_ADMIN_USER"] = account.owner
        os.environ["AGL_COLLECTOR"] = COLLECTOR
        os.environ.pop("AGL_COLLECTOR_KEY", None)
        if any(name.startswith("AGL_LINK_") for name in os.environ):
            os.environ["AGL_COLLECTOR_KEY"] = collector_key(DATA, account)
        app = create_app(
            DATA / "workspace.json", origin=ORIGIN, local=LocalAccess(account, TICKETS, state=DATA)
        )
        uvicorn.run(app, host="0.0.0.0", port=8765, access_log=False, proxy_headers=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("index", "provision", "serve", "open"))
    args = parser.parse_args()
    try:
        run(args.command)
    except (OSError, ValueError, KeyError, Problem, OpenVikingError, httpx.HTTPError) as exc:
        # Never log connection details, credentials or SDK response bodies.
        status = (
            f" HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else ""
        )
        print(
            f"Local Studio {args.command} failed ({type(exc).__name__}{status}). "
            "See the local deployment guide.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
