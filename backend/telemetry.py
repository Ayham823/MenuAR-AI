"""Request timing, error counts and periodic resource samples for one server process."""

import json
import logging
import os
from collections import deque
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from shutil import disk_usage
from threading import Event, Lock, Thread
from time import monotonic, perf_counter, process_time

from backend.hostinfo import host_cpu_times, host_memory, process_rss
from backend.oplog import frames

SAMPLE_SECONDS = 5
SAMPLES = 360
DURATIONS = 256
MAX_KEYS = 200
MAX_CODE_BYTES = 2048
MAX_WALK_FILES = 20_000
MAX_WALK_SECONDS = 1.0
STORAGE_SECONDS = 60
AREAS = ("blobs", "staging", "quarantine", "generation", "logs")
logger = logging.getLogger("menuar.telemetry")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def percentile(values: list[float], share: float) -> float | None:
    """Nearest-rank percentile of recorded values."""
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, ceil(share * len(ordered)) - 1)], 3)


class Requests:
    """Aggregates by route template. Holds no addresses, identifiers or request content."""

    def __init__(self):
        self._lock = Lock()
        self._routes: dict[str, dict] = {}
        self._errors: dict[str, dict] = {}
        self.active = 0
        self.total = 0

    def begin(self) -> None:
        with self._lock:
            self.active += 1

    def end(self, route: str, status: int, duration_ms: float, code: str | None) -> None:
        with self._lock:
            self.active -= 1
            self.total += 1
            if route not in self._routes and len(self._routes) >= MAX_KEYS:
                route = "(other)"
            item = self._routes.setdefault(
                route,
                {"count": 0, "rejected": 0, "failed": 0, "durations": deque(maxlen=DURATIONS)},
            )
            item["count"] += 1
            item["durations"].append(duration_ms)
            if status < 400:
                return
            item["failed" if status >= 500 else "rejected"] += 1
            code = code or f"http_{status}"
            if code not in self._errors and len(self._errors) >= MAX_KEYS:
                code = "(other)"
            error = self._errors.setdefault(code, {"count": 0})
            error["count"] += 1
            error.update(status=status, route=route, last_at=now())

    def routes(self) -> list[dict]:
        with self._lock:
            rows = [
                (route, item["count"], item["rejected"], item["failed"], list(item["durations"]))
                for route, item in self._routes.items()
            ]
        result = [
            {
                "route": route,
                "count": count,
                "rejected": rejected,
                "failed": failed,
                "p50_ms": percentile(durations, 0.5),
                "p95_ms": percentile(durations, 0.95),
                "max_ms": round(max(durations), 3),
            }
            for route, count, rejected, failed, durations in rows
        ]
        return sorted(result, key=lambda row: row["p95_ms"], reverse=True)

    def errors(self) -> list[dict]:
        with self._lock:
            rows = [{"code": code, **item} for code, item in self._errors.items()]
        return sorted(rows, key=lambda row: (row["status"] < 500, -row["count"]))


def route_label(scope) -> str:
    route = getattr(scope.get("route"), "path", None)
    if route is None:
        static = scope.get("path", "").startswith("/workspace-static/")
        route = "/workspace-static" if static else "(no route)"
    method = scope.get("method", "")
    known = method in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
    return f"{method if known else 'OTHER'} {route}"


def response_code(body: bytes) -> str | None:
    try:
        code = json.loads(body)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None
    return code if isinstance(code, str) and len(code) <= 80 else None


class Telemetry:
    """Outermost application middleware: times whole responses and records unhandled exceptions."""

    def __init__(self, app, requests: Requests):
        self.app = app
        self.requests = requests

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        status, body, code = 0, bytearray(), None
        started = perf_counter()

        async def observe(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif status >= 400 and len(body) <= MAX_CODE_BYTES:
                body.extend(message.get("body", b"")[: MAX_CODE_BYTES + 1])
            await send(message)

        self.requests.begin()
        try:
            await self.app(scope, receive, observe)
        except Exception as error:
            status, code = 500, "internal_error"
            logger.error(
                json.dumps(
                    {
                        "event": "unhandled_exception",
                        "code": code,
                        "route": route_label(scope),
                        "request_id": scope.get("state", {}).get("request_id"),
                        "exception_type": type(error).__name__,
                        "location": " < ".join(reversed(frames(error, 3))),
                    }
                )
            )
            raise
        finally:
            if status >= 400 and code is None and len(body) <= MAX_CODE_BYTES:
                code = response_code(bytes(body))
            # 499: the client left before any response started.
            self.requests.end(
                route_label(scope), status or 499, (perf_counter() - started) * 1000, code
            )


class Sampler:
    """Samples this process and the host on a background thread while the server runs."""

    def __init__(self, root: Path, seconds: float = SAMPLE_SECONDS):
        self.root = root
        self.seconds = seconds
        self._samples: deque[dict] = deque(maxlen=SAMPLES)
        self._lock = Lock()
        self._stop = Event()
        self._thread: Thread | None = None
        self._last = None

    def sample(self) -> dict:
        wall, process, host = monotonic(), process_time(), host_cpu_times()
        memory = host_memory()
        try:
            free = disk_usage(self.root).free
        except OSError:
            free = None
        value = {
            "at": now(),
            "process_cpu_percent": None,
            "host_cpu_percent": None,
            "process_rss_bytes": process_rss(),
            "host_memory_percent": round(100 * (1 - memory[1] / memory[0]), 1) if memory else None,
            "free_storage_bytes": free,
        }
        with self._lock:
            if self._last is not None:
                last_wall, last_process, last_host = self._last
                capacity = (wall - last_wall) * (os.cpu_count() or 1)
                if capacity > 0:
                    share = 100 * (process - last_process) / capacity
                    value["process_cpu_percent"] = round(min(100.0, max(0.0, share)), 1)
                if host and last_host and host[1] > last_host[1]:
                    share = 100 * (host[0] - last_host[0]) / (host[1] - last_host[1])
                    value["host_cpu_percent"] = round(min(100.0, max(0.0, share)), 1)
            self._last = wall, process, host
            self._samples.append(value)
        return value

    def _run(self) -> None:
        while not self._stop.wait(self.seconds):
            self.sample()

    def start(self) -> None:
        self.sample()
        self._thread = Thread(target=self._run, name="menuar-sampler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def history(self) -> list[dict]:
        with self._lock:
            return list(self._samples)


def folder_size(path: Path, deadline: float) -> dict:
    """Bytes and file count without following links; incomplete walks say so."""
    size = files = 0
    complete = True
    pending = [path]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for item in entries:
                    if item.is_symlink() or item.is_junction():
                        continue
                    if item.is_dir(follow_symlinks=False):
                        pending.append(item.path)
                    else:
                        # Not item.stat(): Windows caches an outdated size for files that are open.
                        size += os.stat(item.path).st_size
                        files += 1
        except FileNotFoundError:
            continue
        except OSError:
            complete = False
        if files >= MAX_WALK_FILES or monotonic() > deadline:
            complete = complete and not pending
            break
    return {"bytes": size, "files": files, "complete": complete}


class Storage:
    """Workspace storage by area, measured at most once a minute."""

    def __init__(self, root: Path, database: Path):
        self.root = root
        self.database = database
        self._lock = Lock()
        self._value: list[dict] | None = None
        self._expires = 0.0

    def read(self) -> list[dict]:
        with self._lock:
            if self._value is None or monotonic() >= self._expires:
                try:
                    size = self.database.stat().st_size
                    rows = [{"area": "database", "bytes": size, "files": 1, "complete": True}]
                except OSError:
                    rows = [{"area": "database", "bytes": None, "files": 0, "complete": False}]
                for name in AREAS:
                    deadline = monotonic() + MAX_WALK_SECONDS
                    rows.append({"area": name, **folder_size(self.root / name, deadline)})
                self._value, self._expires = rows, monotonic() + STORAGE_SECONDS
            return self._value
