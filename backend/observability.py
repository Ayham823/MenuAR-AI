"""Collects health, performance, errors, logs and security posture for Project Control."""

import logging
from contextlib import asynccontextmanager
from threading import Lock
from time import monotonic

from fastapi import FastAPI

from backend import health
from backend.diagnostics import explain
from backend.errors import Fault
from backend.oplog import OperationalLog
from backend.security import SecurityBoundary
from backend.settings import Settings
from backend.telemetry import Requests, Sampler, Storage, Telemetry, now
from frontend.catalog import Platform

VERSION = 1
SLOW_ROUTES = 12
LOG_ITEMS = 20
HEALTH_SECONDS = 15
PACKAGE_SECONDS = 300
logger = logging.getLogger("menuar.observability")


class Cached:
    def __init__(self, seconds: float):
        self.seconds = seconds
        self._lock = Lock()
        self._value = None
        self._expires = 0.0

    def get(self, compute):
        with self._lock:
            if self._value is None or monotonic() >= self._expires:
                self._value, self._expires = compute(), monotonic() + self.seconds
            return self._value


class Observability:
    def __init__(self, app: FastAPI, settings: Settings):
        self.app = app
        self.settings = settings
        self.requests = Requests()
        self.sampler = Sampler(settings.root)
        self.storage = Storage(settings.root, settings.database)
        self.log = OperationalLog(settings.root)
        self.started_at = now()
        self._started = monotonic()
        self._packages = Cached(PACKAGE_SECONDS)
        self._database = Cached(HEALTH_SECONDS)
        self._runs = Cached(HEALTH_SECONDS)

    def start(self) -> None:
        self.log.open()
        self.sampler.start()
        logger.info('{"event":"server_started"}')

    def stop(self) -> None:
        logger.info('{"event":"server_stopped"}')
        self.sampler.stop()
        self.log.close()

    # Services

    def _artifacts(self, storage: list[dict]) -> dict:
        name = "Artifact store"
        try:
            self.app.state.service.store.ready()
        except (OSError, Fault):
            return health.check("artifacts", name, "failed", "Folders unavailable", "not_ready")
        used = next(row["bytes"] for row in storage if row["area"] == "blobs")
        budget = self.settings.max_committed_bytes
        detail = f"{used / 2**20:.1f} MiB of the {budget / 2**20:.0f} MiB budget"
        if used >= 0.8 * budget:
            return health.check("artifacts", name, "degraded", detail, "artifact_budget_near")
        return health.check("artifacts", name, "ok", detail)

    def _access(self) -> dict:
        name = "Workspace access"
        try:
            for platform in Platform:
                self.app.state.local_workspace.get(platform)
        except Fault as error:
            return health.check("access", name, "failed", "A read grant is unavailable", error.code)
        return health.check("access", name, "ok", "Research and Control read grants are active")

    def _logging(self) -> dict:
        name, dropped = "Log file", self.log.dropped
        if self.log.file is None:
            return health.check("log", name, "degraded", "Memory only", "log_unavailable")
        if dropped:
            detail = f"{dropped} entries could not be written"
            return health.check("log", name, "degraded", detail, "log_unavailable")
        return health.check("log", name, "ok", "logs/menuar.jsonl, rotated at 2 MiB, 5 files kept")

    def _generation(self, packages: list[dict]) -> dict:
        name = "Reconstruction runner"
        store = getattr(self.app.state, "generation", None)
        if store is None:
            return health.check("generation", name, "off", "Start with --enable-generation")
        needed = {"pycolmap", "pillow"}
        if any(row["id"] in needed and row["status"] != "ok" for row in packages):
            return health.check(
                "generation", name, "failed", "Engine packages differ", "package_missing"
            )
        busy = store.lock.locked()
        return health.check("generation", name, "ok", "Running a job" if busy else "Idle")

    def _phone(self) -> dict:
        share = getattr(self.app.state, "phone_share", None)
        if share is None:
            return health.check("phone", "Phone sharing", "off", "Not started")
        detail = "Expired" if share.expired() else "On. Reachable on this Wi-Fi with the link"
        return health.check("phone", "Phone sharing", "ok", detail)

    def services(self, storage: list[dict], packages: list[dict]) -> list[dict]:
        checks = (
            (
                "database",
                lambda: self._database.get(lambda: health.database(self.settings.database)),
            ),
            ("artifacts", lambda: self._artifacts(storage)),
            ("access", self._access),
            ("log", self._logging),
            ("generation", lambda: self._generation(packages)),
            ("phone", self._phone),
            ("disk", lambda: health.disk(self.settings.root)),
            ("memory", health.memory),
        )
        rows = []
        for ident, run in checks:
            try:
                rows.append(run())
            except Exception:  # one broken check must not hide the others
                logger.exception("health check failed")
                rows.append(health.check(ident, ident, "unknown", "Check failed", "check_failed"))
        return rows

    # Security posture

    def security(self, errors: list[dict]) -> list[dict]:
        local = self.settings.workspace_origin is not None
        sharing = getattr(self.app.state, "phone_share", None)
        shared = sharing is not None and not sharing.expired()
        denied = sum(row["count"] for row in errors if row["status"] in (401, 403))
        generation = getattr(self.app.state, "generation", None) is not None
        return [
            {
                "name": "Local address only",
                "status": "ok" if local else "review",
                "detail": "Requests that name another host are refused"
                if local
                else "No local origin is configured, so Host names are not checked",
            },
            {
                "name": "Browser protections",
                "status": "ok",
                "detail": "Content policy, framing, referrer and device-access headers on responses",
            },
            {
                "name": "Dashboard access",
                "status": "ok",
                "detail": "Read-only Control grant, renewed on every start",
            },
            {
                "name": "Photo uploads",
                "status": "ok",
                "detail": "On for this computer" if generation else "Off",
            },
            {
                "name": "Phone sharing",
                "status": "review" if shared else "ok",
                "detail": "On. Devices on this Wi-Fi that have the link can read shared models"
                if shared
                else "Off",
            },
            {
                "name": "Refused access",
                "status": "ok",
                "detail": f"{denied} requests refused since start",
            },
        ]

    def snapshot(self) -> dict:
        packages = self._packages.get(lambda: [*health.packages(), health.blender()])
        storage = self.storage.read()
        services = self.services(storage, packages)
        engines = health.engines(packages)
        store = getattr(self.app.state, "generation", None)
        active = getattr(store, "current", None)
        runs = self._runs.get(
            lambda: health.runs(self.settings.root, active.hex if active is not None else None)
        )
        errors = [{**row, **explain(row["code"])} for row in self.requests.errors()]
        attention = [
            {"source": row["name"], "status": row["status"], "detail": row["detail"]}
            | {key: row["problem"][key] for key in ("cause", "action")}
            for row in (*services, *engines)
            if "problem" in row
        ] + [
            {
                "source": row["route"],
                "status": "failed",
                "detail": f"{row['code']}, {row['count']} times, last {row['last_at']}",
                "cause": row["cause"],
                "action": row["action"],
            }
            for row in errors
            if row["status"] >= 500
        ]
        attention.sort(key=lambda row: row["status"] != "failed")
        failing = any(row["status"] == "failed" for row in attention)
        return {
            "version": VERSION,
            "at": now(),
            "started_at": self.started_at,
            "uptime_seconds": round(monotonic() - self._started),
            "status": "failed" if failing else health.overall([*services, *engines]),
            "attention": attention,
            "services": services,
            "engines": engines,
            "packages": packages,
            "samples": self.sampler.history(),
            "sample_seconds": self.sampler.seconds,
            "storage": storage,
            "requests": {
                "total": self.requests.total,
                "active": self.requests.active,
                "routes": self.requests.routes()[:SLOW_ROUTES],
            },
            "runs": runs,
            "errors": errors,
            "log": self.log.problems.recent(LOG_ITEMS),
            "security": self.security(errors),
        }


def install(app: FastAPI, settings: Settings) -> None:
    """Add middleware and run the collector for the lifetime of the application."""
    monitor = Observability(app, settings)
    app.state.observability = monitor
    app.add_middleware(SecurityBoundary, local_only=settings.workspace_origin is not None)
    app.add_middleware(Telemetry, requests=monitor.requests)
    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(running: FastAPI):
        async with inner(running) as state:
            monitor.start()
            try:
                yield state
            finally:
                monitor.stop()

    app.router.lifespan_context = lifespan
