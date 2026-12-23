"""One structured log for the server: JSON lines on disk and a short in-memory view of problems.

Records carry an event name and bounded fields. Exception messages, request content, credentials
and local home paths are left out; the exception type and code locations are kept instead.
"""

import json
import logging
import re
import traceback
from collections import deque
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock

FORMAT = "menuar.log.v1"
DIRECTORY = "logs"
FILE = "menuar.jsonl"
MAX_BYTES = 2 * 1024 * 1024
BACKUPS = 4
RECENT = 100
MAX_TEXT = 400
SOURCES = ("menuar", "backend", "uvicorn.error")
EXTRAS = ("request_id", "exception_type", "code", "route", "status", "run_id")
ROOT = Path(__file__).resolve().parents[1]
SECRET = re.compile(
    r"(?i)(bearer\s+)\S+|((?:token|secret|password|authorization|api[_-]?key)\"?\s*[=:]\s*\"?)[^\s\",}]+"
)
OPAQUE = re.compile(r"[A-Za-z0-9_-]{40,}")


def redact(text: str) -> str:
    text = SECRET.sub(lambda m: (m[1] or m[2]) + "[redacted]", text)
    text = OPAQUE.sub("[redacted]", text)
    home = str(Path.home())
    for form in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = re.sub(re.escape(form), "~", text, flags=re.IGNORECASE)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "…"


def _clean(value):
    if value is None or isinstance(value, bool | int | float):
        return value
    return redact(str(value))


def frames(error: BaseException, limit: int = 8) -> list[str]:
    """Innermost code locations. Source text and local values are never included."""
    found = []
    for frame in traceback.extract_tb(error.__traceback__)[-limit:]:
        path = Path(frame.filename)
        try:
            name = path.resolve().relative_to(ROOT).as_posix()
        except (OSError, ValueError):
            name = path.name
        found.append(f"{name}:{frame.lineno} {frame.name}")
    return found


def entry(record: logging.LogRecord) -> dict:
    """The version 1 log entry of any standard logging record."""
    message = record.getMessage()
    fields = None
    if message.startswith("{"):
        try:
            fields = json.loads(message)
        except ValueError:
            pass
    if not isinstance(fields, dict) or not isinstance(fields.get("event"), str):
        fields = {"event": "message", "message": message}
    result = {
        "format": FORMAT,
        "at": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
        "level": record.levelname,
        "logger": record.name,
    }
    result.update((key, _clean(value)) for key, value in fields.items() if key not in result)
    for name in EXTRAS:
        if name in record.__dict__ and name not in result:
            result[name] = _clean(record.__dict__[name])
    if record.exc_info and record.exc_info[1] is not None:
        result["exception_type"] = type(record.exc_info[1]).__name__
        result["frames"] = frames(record.exc_info[1])
    return result


class LogFile(RotatingFileHandler):
    """Bounded log file. A locked or full disk drops entries and is reported as a health problem."""

    def __init__(self, path: Path):
        super().__init__(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        self.dropped = 0

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(entry(record), ensure_ascii=False, separators=(",", ":"))

    def doRollover(self) -> None:  # noqa: N802
        try:
            super().doRollover()
        except OSError:  # Windows: another program has the file open; continue in the same file
            if self.stream is None:
                self.stream = self._open()

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        self.dropped += 1


class Problems(logging.Handler):
    """The latest warnings and failed responses for the dashboard, without request identifiers."""

    def __init__(self):
        super().__init__()
        self._items: deque[dict] = deque(maxlen=RECENT)
        self._guard = Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            value = entry(record)
        except Exception:  # logging must never break the caller
            return
        if record.levelno < logging.WARNING:
            return
        value = {k: v for k, v in value.items() if k not in ("format", "request_id", "run_id")}
        with self._guard:
            self._items.append(value)

    def recent(self, limit: int) -> list[dict]:
        with self._guard:
            return list(self._items)[::-1][:limit]


def _repeated(record: logging.LogRecord) -> bool:
    """uvicorn repeats an unhandled exception that telemetry already recorded with its request."""
    return record.name != "uvicorn.error" or not record.exc_info


class OperationalLog:
    def __init__(self, root: Path):
        self.directory = root / DIRECTORY
        self.path = self.directory / FILE
        self.problems = Problems()
        self.file: LogFile | None = None
        self._levels: dict[str, int] = {}

    def open(self) -> None:
        handlers: list[logging.Handler] = [self.problems]
        try:
            if any(path.is_symlink() or path.is_junction() for path in (self.directory, self.path)):
                raise OSError("log location is a link")
            self.directory.mkdir(exist_ok=True)
            self.file = LogFile(self.path)
            handlers.append(self.file)
        except OSError:
            self.file = None
        for name in SOURCES:
            logger = logging.getLogger(name)
            self._levels[name] = logger.level
            if name != "uvicorn.error":
                logger.setLevel(logging.INFO)
            for handler in handlers:
                logger.addHandler(handler)
        for handler in handlers:
            handler.addFilter(_repeated)

    def close(self) -> None:
        for name, level in self._levels.items():
            logger = logging.getLogger(name)
            logger.removeHandler(self.problems)
            if self.file is not None:
                logger.removeHandler(self.file)
            logger.setLevel(level)
        self._levels.clear()
        if self.file is not None:
            self.file.close()
            self.file = None

    @property
    def dropped(self) -> int:
        return self.file.dropped if self.file is not None else 0


def read_entries(directory: Path):
    """Saved entries, oldest first. Damaged lines are skipped."""
    names = [f"{FILE}.{number}" for number in range(BACKUPS, 0, -1)] + [FILE]
    for name in names:
        try:
            with (directory / name).open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    try:
                        value = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(value, dict) and value.get("format") == FORMAT:
                        yield value
        except OSError:
            continue
