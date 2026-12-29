"""One independently scheduled worker per source, using the existing CLI sync operation."""

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Problem, Workspace
from ..intake import collect, one
from .auth import Sessions
from .config import ServerConfig, WorkspaceStore, check_link_bindings, configured_links

if TYPE_CHECKING:
    from ..local.access import LocalAccess


@dataclass
class Worker:
    wake: threading.Event = field(default_factory=threading.Event)
    running: threading.Event = field(default_factory=threading.Event)
    failure: dict[str, Any] | None = None


class Studio:
    """Manage one workspace. Checkpoints and source controls remain in OpenViking."""

    def __init__(self, path: Path, settings: ServerConfig, *, local: "LocalAccess | None" = None):
        self.settings = settings
        self.links = configured_links()
        self.store = WorkspaceStore(path, settings)
        check_link_bindings(self.workspace, self.links, settings.admin_user)
        self.local = local
        if local:
            local.check(self.workspace)
        self.sessions = Sessions(devices=local.devices if local else None)
        self._workers: dict[str, Worker] = {}
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()
        self._shutdown = threading.Event()

    @property
    def workspace(self) -> Workspace:
        return self.store.current.workspace

    def start(self) -> None:
        """Only start workers for new scopes. Changing a view cannot initiate a backfill."""
        with self._lock:
            config = self.workspace
            if not config.sync or self._shutdown.is_set():
                return
            for name in config.sync.sources:
                if name in self._workers:
                    continue
                worker = Worker()
                thread = threading.Thread(
                    target=self._follow, args=(name, worker), name=f"agl-{name}", daemon=True
                )
                self._workers[name] = worker
                self._threads.append(thread)
                thread.start()

    def _follow(self, name: str, worker: Worker) -> None:
        while not self._shutdown.is_set():
            worker.wake.clear()
            config = self.workspace
            worker.running.set()
            try:
                result = one(config, name, "once")
                worker.failure = result if "mode" not in result else None
            finally:
                worker.running.clear()
            if not self._shutdown.is_set():
                worker.wake.wait(config.intake().interval_seconds)

    def stop(self) -> None:
        self._shutdown.set()
        with self._lock:
            for worker in self._workers.values():
                worker.wake.set()
        for thread in self._threads:
            thread.join()

    def status(self) -> dict[str, dict[str, Any]]:
        config = self.workspace
        if not config.sync:
            return {}
        reports = collect(config, list(config.sync.sources), "status")
        for name, report in reports.items():
            worker = self._workers.get(name)
            if worker and worker.failure and report.get("mode") == "active":
                report.update(worker.failure, available=0)
            report["running"] = bool(worker and worker.running.is_set())
        return reports

    def control(self, name: str, action: str) -> None:
        """Persist controls before notifying the worker. Never start a second scanner."""
        if name not in self._workers:
            raise Problem("not_visible")
        if action != "sync":
            result = one(self.workspace, name, action)
            if "mode" not in result:
                raise Problem(result["error"])
        if action in ("sync", "resume"):
            self._workers[name].wake.set()
