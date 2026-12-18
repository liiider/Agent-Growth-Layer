"""Shared public errors. Do not reflect input data, paths or SQLite diagnostics."""

import sqlite3
from collections.abc import Callable
from typing import Any

import yaml
from agent_growth.project import ProjectError
from pydantic import ValidationError

from server.core.errors import ConflictError, NotFoundError


def guarded(call: Callable[[], dict[str, Any]]) -> tuple[int, dict[str, Any]]:
    try:
        return 0, call()
    except ProjectError as error:
        return 2, {"error": "project", "message": str(error)}
    except ConflictError as error:
        return 3, {"error": "conflict", "message": str(error)}
    except NotFoundError:
        return 4, {"error": "not_found", "message": "Check the identifier and current project."}
    except TimeoutError:
        return 5, {"error": "busy", "message": "Database busy. Retry the unchanged event."}
    except ValidationError as error:
        codes = sorted({issue["type"] for issue in error.errors(include_input=False)})
        return 2, {
            "error": "invalid_request",
            "message": "Check required fields and types.",
            "issues": codes,
        }
    except (ValueError, RecursionError, OverflowError):
        return 2, {
            "error": "invalid_request",
            "message": "Check UTF-8 JSON, event IDs and version IDs. Use agl --help.",
        }
    except (OSError, sqlite3.Error, yaml.YAMLError):
        return 5, {
            "error": "storage",
            "message": "Check access and run agl doctor in the project.",
        }
