"""JSON command line for the current project. No path override or implicit parent search."""

import argparse
import json
import sys
from typing import Any, NoReturn

from agent_growth import __version__, local
from agent_growth.boundary import guarded
from agent_growth.operations import OPERATIONS, Record
from agent_growth.project import MAX_REQUEST_SIZE, Project, ProjectError, parse_object

_COMMAND_TO_TOOL = {
    "guide": "get_guidance",
    "learn": "record_experience",
    "feedback": "submit_feedback",
    "skills": "search_skills",
    "evidence": "get_evidence",
    "report": "get_growth_report",
}


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs, allow_abbrev=False)

    def error(self, message: str) -> NoReturn:
        raise ValueError("Check command arguments.")


def parser() -> Parser:
    app = Parser(prog="agl", description=__doc__)
    app.add_argument("--version", action="version", version=json.dumps({"version": __version__}))
    commands = app.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Bind a new .agl store in this directory")
    init.add_argument("--agent-id", default="codex")
    init.add_argument("--domain", default="software_engineering")
    init.add_argument("--intent", default="code_change")
    init.add_argument("--retrieval-strategy", default="recency", choices=("recency", "bm25"))
    init.add_argument("--retrieval-limit", type=int, default=10)
    init.add_argument("--prompt-budget", type=int, default=2048)
    commands.add_parser("doctor", help="Check configuration, database and seed templates")
    commands.add_parser("status", help="Show scope and evidence counts")
    guide = commands.add_parser("guide", help="Request guidance before a task")
    guide.add_argument("--task-id", required=True)
    guide.add_argument("--run-id", required=True)
    guide.add_argument("--event-id")
    guide.add_argument("--message", default="")
    guide.add_argument("--risk-level", default="low", choices=("low", "medium", "high"))
    for name, fields in (
        ("learn", "task_id, run_id, guidance_id, user_input, agent_output and outcome"),
        ("feedback", "experience_id, event_id, feedback_type and content"),
        ("build", "name, cognition_ids and event_id"),
        ("exam", "event_id, skill_version, evaluator and cases"),
        ("review", "event_id, skill_version, reviewer, decision and exam_id for approval"),
    ):
        help_text = "Read one UTF-8 JSON object from stdin with " + fields
        command = commands.add_parser(name, help=help_text, description=help_text)
        if name in {"exam", "review"}:
            command.add_argument("skill_id")
    skills = commands.add_parser("skills", help="Find project skills by name and status")
    skills.add_argument("--query", default="")
    skills.add_argument("--status")
    skills.add_argument("--limit", type=int, default=25)
    experiences = commands.add_parser("experiences", help="List experiences or inspect one trace")
    experiences.add_argument("key", nargs="?")
    experiences.add_argument("--limit", type=int, default=25)
    trace = commands.add_parser("evidence", help="Inspect a redacted evidence trace")
    trace.add_argument("kind", choices=("skill", "experience", "run", "guidance", "cognition"))
    trace.add_argument("id")
    trace.add_argument("--version")
    report = commands.add_parser("report", help="Compare recorded runs")
    report.add_argument("--limit", type=int, default=25)
    report.add_argument("--stdin", action="store_true", help="Read named groups as JSON")
    hold = commands.add_parser("quarantine", help="Withdraw one version as maintainer")
    hold.add_argument("skill_id")
    hold.add_argument("--version", required=True, dest="skill_version")
    hold.add_argument("--event-id", required=True)
    hold.add_argument("--reviewer", required=True)
    hold.add_argument("--notes", default="")
    commands.add_parser("index", help="Rebuild FTS5").add_argument("action", choices=["rebuild"])
    commands.add_parser("skill", help="Install the local Codex skill").add_argument(
        "action", choices=["install"]
    )
    commands.add_parser("mcp", help="Run the optional MCP stdio server for this project")
    return app


def _stdin() -> str:
    if sys.stdin.isatty():
        raise ValueError("Pipe a JSON request to this command.")
    return sys.stdin.buffer.read(MAX_REQUEST_SIZE + 1).decode("utf-8")


def _dispatch(argv: list[str], text: str | None) -> Record:
    values = vars(parser().parse_args(argv))
    command = values.pop("command")
    if command == "init":
        return local.status(Project.initialize(**values))
    project = Project.open()
    if command in {"status", "doctor"}:
        return local.status(project, doctor=command == "doctor")
    if command == "mcp":
        try:
            from agent_growth.mcp_server import serve
        except ImportError as exc:
            raise ProjectError("Install agent-growth-layer[mcp] in this environment.") from exc
        serve(project)
        return {}
    if command == "skill":
        return project.install_skill()
    if command == "index":
        return local.rebuild(project)
    if command == "experiences":
        return local.experiences(project, **values)
    needs_body = command in {"learn", "feedback", "exam", "build", "review"}
    custom_report = values.pop("stdin", False)
    if needs_body or custom_report or (command == "report" and text):
        body = parse_object(_stdin() if text is None else text)
        if command in {"build", "exam", "review"}:
            return local.maintain(project, command, values.get("skill_id"), body)
        values = body
    if command == "quarantine":
        key = values.pop("skill_id")
        return local.maintain(project, command, key, dict(decision="quarantine", **values))
    operation = OPERATIONS[_COMMAND_TO_TOOL[command]].model_validate(values)
    return operation.perform(project)


def execute(argv: list[str], text: str | None = None) -> tuple[int, Record]:
    code, payload = guarded(lambda: _dispatch(argv, text))
    if payload.get("passed") is False:
        code = 1
    return code, payload


def main() -> int:
    code, payload = execute(sys.argv[1:])
    if payload:
        destination = sys.stderr if sys.argv[1:2] == ["mcp"] else sys.stdout
        destination.buffer.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    return code
