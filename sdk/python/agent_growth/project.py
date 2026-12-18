"""Local project binding. No lookup in parent folders, environment variables or tool inputs."""

import json
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from agent_growth.engine import GrowthEngine
from pydantic import BaseModel, ConfigDict, Field

from server.models.tracking import Identifier
from server.storage.events import digest
from server.storage.sqlite import connect

MAX_REQUEST_SIZE = 1_048_576
CONFIG = "project.json"
DATABASE = "growth.db"


class ProjectError(Exception):
    """Only safe, operator-facing messages belong here."""


def _unique(fields: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(fields)) != len(fields):
        raise ValueError("Duplicate JSON keys.")
    return dict(fields)


def _nonfinite(_: str) -> None:
    raise ValueError("Expected a finite value.")


def parse_object(text: str) -> dict[str, Any]:
    if len(text.encode("utf-8")) > MAX_REQUEST_SIZE:
        raise ValueError("Input too large.")
    data = json.loads(
        text.removeprefix("\ufeff"), object_pairs_hook=_unique, parse_constant=_nonfinite
    )
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    return data


class ProjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    schema_version: Literal[1] = 1
    project_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    agent_id: Identifier = "codex"
    domain: Identifier = "software_engineering"
    intent: Identifier = "code_change"
    retrieval_strategy: Literal["recency", "bm25"] = "recency"
    retrieval_limit: int = Field(10, ge=1, le=100)
    prompt_budget: int = Field(2048, ge=1, le=100_000)

    @property
    def scope(self) -> dict[str, str]:
        return {"agent_id": self.agent_id, "domain": self.domain, "intent": self.intent}


def _plain(path: Path, *, folder: bool = False) -> None:
    details = path.lstat()
    reparse = getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    kind = stat.S_ISDIR(details.st_mode) if folder else stat.S_ISREG(details.st_mode)
    if reparse or not kind or (not folder and details.st_nlink != 1):
        raise ProjectError("Refusing a linked or unusual project file. Use a private local copy.")


def _current_root() -> Path:
    # Some Windows hosts permit lstat but deny opening directory handles for realpath.
    # Bind the absolute cwd and its filesystem identity, even under those restrictions.
    root = Path.cwd()
    _plain(root, folder=True)
    return root


def _load(root: Path) -> ProjectConfig:
    folder = root / ".agl"
    try:
        _plain(folder, folder=True)
        config = folder / CONFIG
        _plain(config)
        if config.stat().st_size > 8192:
            raise ValueError("Config too large")
        return ProjectConfig.model_validate(parse_object(config.read_text(encoding="utf-8")))
    except FileNotFoundError as exc:
        raise ProjectError(
            "No project binding. Run agl init in a new project or restore .agl/project.json."
        ) from exc
    except (OSError, ValueError, RecursionError) as exc:
        raise ProjectError("Check .agl/project.json and restore the original settings.") from exc


@dataclass(frozen=True)
class Project:
    root: Path
    config: ProjectConfig

    @property
    def database(self) -> Path:
        return self.root / ".agl" / DATABASE

    @property
    def url(self) -> str:
        return f"sqlite:///{self.database}"

    def _binding(self) -> str:
        _plain(self.root, folder=True)
        info = self.root.lstat()
        return digest(
            [
                os.path.normcase(str(self.root)),
                info.st_dev,
                info.st_ino,
                self.config.project_id,
                self.config.scope,
            ]
        )

    @classmethod
    def initialize(cls, **options: Any) -> "Project":
        root = _current_root()
        config = ProjectConfig(project_id=uuid4().hex, **options)
        folder = root / ".agl"
        try:
            folder.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise ProjectError("Existing .agl directory. Use agl doctor to check it.") from exc
        _plain(folder, folder=True)
        with (folder / ".gitignore").open("x", encoding="utf-8") as stream:
            stream.write("*\n")
        project = cls(root, config)
        with project.database.open("xb"):
            pass
        GrowthEngine(project.database)
        with connect(project.url, write=True) as db:
            db.execute(
                "CREATE TABLE project_binding "
                "(id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT NOT NULL)"
            )
            db.execute("INSERT INTO project_binding VALUES(1,?)", (project._binding(),))
        # Publish the marker only after the schema and binding have committed.
        with (folder / CONFIG).open("x", encoding="utf-8") as stream:
            stream.write(config.model_dump_json(indent=2) + "\n")
        return project

    @classmethod
    def open(cls) -> "Project":
        root = _current_root()
        project = cls(root, _load(root))
        project.check()
        return project

    def check(self) -> None:
        if _load(self.root) != self.config:
            raise ProjectError("Project settings changed. Check agl doctor and restart the host.")
        try:
            _plain(self.database)
            for suffix in ("-journal", "-wal", "-shm"):
                path = self.database.with_name(DATABASE + suffix)
                if os.path.lexists(path):
                    _plain(path)
            uri = self.database.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                row = db.execute("SELECT hash FROM project_binding WHERE id=1").fetchone()
        except (OSError, sqlite3.Error) as exc:
            raise ProjectError(
                "Cannot read project binding. Restore the original .agl directory."
            ) from exc
        if not row or row[0] != self._binding():
            raise ProjectError("Wrong project. Use the original project folder and database.")

    def engine(self) -> GrowthEngine:
        self.check()
        return GrowthEngine(
            self.database,
            retrieval_strategy=self.config.retrieval_strategy,
            retrieval_limit=self.config.retrieval_limit,
            prompt_budget=self.config.prompt_budget,
        )

    def install_skill(self) -> dict[str, Any]:
        self.check()
        package = Path(__file__).resolve().parent
        source = package / "_skill" / "SKILL.md"
        if not source.is_file() and package.parent.name == "python":
            source = package.parents[2] / "skills" / "agent-growth" / "SKILL.md"
        if not source.is_file():
            raise ProjectError("Missing packaged SKILL.md. Reinstall the AGL distribution.")
        skill = source.read_bytes()
        folder = self.root
        for part in (".agents", "skills", "agent-growth"):
            folder = folder / part
            folder.mkdir(exist_ok=True)
            _plain(folder, folder=True)
        path = folder / "SKILL.md"
        try:
            with path.open("xb") as stream:
                stream.write(skill)
            installed = True
        except FileExistsError as exc:
            _plain(path)
            if path.stat().st_size != len(skill) or path.read_bytes() != skill:
                raise ProjectError("Existing SKILL.md differs. Review it before updating.") from exc
            installed = False
        return {"installed": installed, "path": path.relative_to(self.root).as_posix()}
