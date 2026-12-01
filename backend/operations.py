"""Bounded operational evidence and fail-closed local compute policy."""

import ctypes
import json
import logging
import os
from collections import deque
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from shutil import disk_usage
from threading import Lock
from time import process_time
from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field

from backend.access import Principal
from backend.errors import Fault
from backend.schemas import Command, IDField
from backend.services import Records, Service
from training.resources import peak_rss_bytes

EVENT_CAPACITY = 128
VISIBLE_EVENTS = 12
logger = logging.getLogger("menuar.operations")


class RequestEvent(Command):
    request_id: IDField
    status: Annotated[int, Field(ge=100, le=599)]
    duration_ms: Annotated[float, Field(ge=0)]
    category: Literal[
        "ok",
        "access",
        "missing",
        "timeout",
        "conflict",
        "budget",
        "invalid",
        "unavailable",
        "internal",
    ]


class RequestEvents:
    def __init__(self):
        self._events: deque[tuple[tuple[str, str], RequestEvent]] = deque(maxlen=EVENT_CAPACITY)
        self._lock = Lock()

    def record(
        self, owner: tuple[str, str] | None, request_id: str, status: int, duration_ms: float
    ) -> None:
        categories = {
            401: "access",
            403: "access",
            404: "missing",
            408: "timeout",
            409: "conflict",
            413: "budget",
            507: "budget",
            503: "unavailable",
        }
        category = categories.get(
            status, "internal" if status >= 500 else "invalid" if status >= 400 else "ok"
        )
        event = RequestEvent(
            request_id=request_id,
            status=status,
            duration_ms=round(duration_ms, 3),
            category=category,
        )
        log_event("http_response", **event.model_dump())
        if owner is not None:
            with self._lock:
                self._events.append((owner, event))

    def recent(self, owner: tuple[str, str]) -> list[RequestEvent]:
        with self._lock:
            return [event for recorded, event in reversed(self._events) if recorded == owner][
                :VISIBLE_EVENTS
            ]


def log_event(event: str, **fields) -> None:
    logger.info(json.dumps({"event": event, **fields}, sort_keys=True, separators=(",", ":")))


def note_control_owner(request: Request, principal: Principal) -> None:
    if (principal.audience, principal.purpose) == ("control", "administration"):
        request.state.operation_owner = (principal.scope, principal.identity)


def _physical_memory() -> int | None:
    if os.name == "nt":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_ulong),
                ("load", ctypes.c_ulong),
                ("totals", ctypes.c_ulonglong * 7),
            ]

        data = MemoryStatus()
        data.size = ctypes.sizeof(data)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
            return data.totals[0] or None
        return None
    try:
        pages, page_size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
        return pages * page_size if pages > 0 and page_size > 0 else None
    except (AttributeError, OSError, ValueError):
        return None


class Resources(Command):
    logical_cpu_count: int | None
    host_ram_bytes: int | None
    free_storage_bytes: int | None
    process_cpu_seconds: float
    process_peak_rss_bytes: int | None
    cuda_usable: bool | None


def resource_snapshot(root: Path) -> Resources:
    try:
        free = disk_usage(root).free
    except OSError:
        free = None
    try:
        peak = peak_rss_bytes() or None
    except (ImportError, OSError):
        peak = None
    try:
        locked_cpu_build = version("torch").endswith("+cpu")
    except PackageNotFoundError:
        locked_cpu_build = False
    return Resources(
        logical_cpu_count=os.cpu_count(),
        host_ram_bytes=_physical_memory(),
        free_storage_bytes=free,
        process_cpu_seconds=round(process_time(), 6),
        process_peak_rss_bytes=peak,
        cuda_usable=False if locked_cpu_build else None,
    )


class CostRequest(Command):
    compute: Literal["local_cpu", "local_gpu", "cloud", "paid_api"]
    planned_seconds: Annotated[int, Field(ge=1, le=604800)] | None = None
    hourly_rate_minor: Annotated[int, Field(ge=0, le=100_000_000)] | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None


class CostEstimate(Command):
    version: Literal[1] = 1
    provenance: Literal["operator_estimate"] = "operator_estimate"
    compute: Literal["local_cpu", "local_gpu", "cloud", "paid_api"]
    planned_seconds: int | None
    hourly_rate_minor: int | None
    currency: str | None
    estimated_minor: int | None
    spending: Literal["no_spending", "blocked"]


def estimate_cost(request: CostRequest) -> CostEstimate:
    if (request.hourly_rate_minor is None) != (request.currency is None):
        raise ValueError("rate and currency must be supplied together")
    estimate = None
    if request.planned_seconds is not None and request.hourly_rate_minor is not None:
        estimate = (request.planned_seconds * request.hourly_rate_minor + 3599) // 3600
    return CostEstimate(
        **request.model_dump(),
        estimated_minor=estimate,
        spending="no_spending"
        if request.compute == "local_cpu" and request.hourly_rate_minor in (None, 0)
        else "blocked",
    )


def require_local_cpu(request: CostRequest) -> None:
    if estimate_cost(request).spending != "no_spending":
        raise Fault(403, "spending_not_authorized")


class JobCounts(Command):
    jobs: int
    jobs_without_attempts: int
    attempts_succeeded: int
    attempts_failed: int


class OperationalSnapshot(Command):
    version: Literal[1] = 1
    readiness: Literal["ready", "unavailable"]
    resources: Resources
    jobs: JobCounts
    recent_requests: list[RequestEvent]
    request_body_timeout_seconds: float
    committed_artifact_budget_bytes: int
    artifact_limit_bytes: int
    paid_compute: Literal["blocked"] = "blocked"


def describe_operations(
    service: Service, events: RequestEvents, records: Records
) -> OperationalSnapshot:
    owner = records.scope, records.identity
    jobs = records.connection.execute(
        """SELECT count(*), coalesce(sum(NOT EXISTS (
            SELECT 1 FROM job_attempts a WHERE a.scope_id=j.scope_id AND a.job_id=j.id
        )), 0) FROM jobs j WHERE j.scope_id=? AND j.created_by=?""",
        owner,
    ).fetchone()
    attempts = records.connection.execute(
        """SELECT coalesce(sum(a.status='succeeded'),0), coalesce(sum(a.status='failed'),0)
           FROM job_attempts a JOIN jobs j ON a.scope_id=j.scope_id AND a.job_id=j.id
           WHERE j.scope_id=? AND j.created_by=?""",
        owner,
    ).fetchone()
    ready = "ready"
    try:
        service.require_ready()
    except Fault:
        ready = "unavailable"
    settings = service.settings
    return OperationalSnapshot(
        readiness=ready,
        resources=resource_snapshot(settings.root),
        jobs=JobCounts(
            jobs=jobs[0],
            jobs_without_attempts=jobs[1],
            attempts_succeeded=attempts[0],
            attempts_failed=attempts[1],
        ),
        recent_requests=events.recent(owner),
        request_body_timeout_seconds=settings.request_body_timeout_s,
        committed_artifact_budget_bytes=settings.max_committed_bytes,
        artifact_limit_bytes=settings.max_artifact_bytes,
    )
