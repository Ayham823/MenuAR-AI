"""Health of local services and of the runtimes behind the eight research engines.

``ok`` means the check ran and passed. For an engine it means its packages are installed at the
pinned versions; it says nothing about reconstruction quality.
"""

import json
import sqlite3
import subprocess
import sys
import tomllib
from collections import Counter
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from shutil import disk_usage
from statistics import median
from time import perf_counter

from backend.database import SCHEMA_VERSION
from backend.diagnostics import explain
from backend.hostinfo import host_memory
from training.records import ResearchError

ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "configs" / "roadmap.json"
PYPROJECT = ROOT / "pyproject.toml"
GIB = 1024**3
LOW_DISK = 5 * GIB
CRITICAL_DISK = GIB
LOW_MEMORY_PERCENT = 90
RUNS = 50
DEEP_SECONDS = 60

# Distribution name: import name. The versions come from pyproject.toml.
PACKAGES = {
    "torch": "torch",
    "numpy": "numpy",
    "pillow": "PIL",
    "pycolmap": "pycolmap",
    "opencv-python-headless": "cv2",
    "scikit-image": "skimage",
    "scipy": "scipy",
    "xatlas": "xatlas",
    "fast-simplification": "fast_simplification",
}
SURFACE = (
    "numpy",
    "pillow",
    "pycolmap",
    "opencv-python-headless",
    "scikit-image",
    "scipy",
    "xatlas",
    "fast-simplification",
)
# Engine: packages its working code imports, then packages only its photo workflows import.
ENGINES = {
    "E01": (("torch",), ("pillow",)),
    "E02": (("torch",), ("pillow", "pycolmap")),
    "E03": (("torch",), SURFACE),
    "E05": ((), ()),
    "E06": (("torch",), ()),
}


def check(ident: str, name: str, status: str, detail: str, code: str | None = None, **extra):
    result = {"id": ident, "name": name, "status": status, "detail": detail, **extra}
    if code is not None:
        result["problem"] = explain(code)
    return result


def pins(path: Path = PYPROJECT) -> dict[str, str]:
    try:
        data = tomllib.loads(path.read_text("utf-8"))
        groups = data.get("dependency-groups", {})
        names = [*data["project"]["dependencies"], *groups.get("dev", []), *groups["engines"]]
        return dict(name.split("==", 1) for name in names if isinstance(name, str) and "==" in name)
    except (OSError, ValueError, KeyError):
        return {}


def packages(deep: bool = False) -> list[dict]:
    """Installed engine packages against the project pins; ``deep`` also imports each one."""
    expected = pins()
    rows = []
    for name, module in PACKAGES.items():
        try:
            installed = version(name)
        except PackageNotFoundError:
            rows.append(
                check(name, name, "missing", "Not installed", "package_missing", version=None)
            )
            continue
        pinned = expected.get(name)
        if pinned is not None and installed != pinned:
            row = check(
                name,
                name,
                "degraded",
                f"Installed {installed}, pinned {pinned}",
                "package_version",
                version=installed,
            )
        else:
            detail = "Matches the project pin" if pinned else "No project pin to compare"
            row = check(name, name, "ok", detail, version=installed)
        if deep:
            started = perf_counter()
            try:
                loaded = subprocess.run(
                    [sys.executable, "-c", f"import {module}"],
                    capture_output=True,
                    timeout=DEEP_SECONDS,
                    check=False,
                ).returncode
            except (OSError, subprocess.TimeoutExpired):
                loaded = None
            if loaded != 0:
                row = check(
                    name, name, "failed", "Import failed", "package_broken", version=installed
                )
            row["import_seconds"] = round(perf_counter() - started, 2)
        rows.append(row)
    return rows


def blender() -> dict:
    from backend.blender_runtime import discover

    try:
        discover()
    except (OSError, ResearchError):
        return check("blender", "Blender 4.5", "missing", "Not found on this computer. Optional.")
    return check("blender", "Blender 4.5", "ok", "Found. The version is checked before each use.")


def engines(installed: list[dict], roadmap: Path = ROADMAP) -> list[dict]:
    state = {row["id"]: row["status"] for row in installed}
    try:
        records = json.loads(roadmap.read_text("utf-8"))["engines"]
    except (OSError, ValueError, KeyError):
        return []
    rows = []
    for record in records:
        ident, stage = record["id"], record["status"]
        base = {"development": stage}
        if ident not in ENGINES or stage in ("held", "unavailable"):
            text = "Held pending release" if stage == "held" else "No working engine yet"
            rows.append(check(ident, record["name"], "not_available", text, **base))
            continue
        required, optional = ENGINES[ident]
        lacking = [name for name in required if state.get(name) in ("missing", "failed")]
        partial = [name for name in (*required, *optional) if state.get(name) != "ok"]
        if lacking:
            detail, status = "Missing " + ", ".join(lacking), "failed"
        elif partial:
            detail, status = "Photo workflows need " + ", ".join(partial), "degraded"
        else:
            detail, status = "Runtime ready", "ok"
        code = None
        if status != "ok":
            found = {state.get(name) for name in partial}
            code = next(
                (
                    value
                    for key, value in (
                        ("missing", "package_missing"),
                        ("failed", "package_broken"),
                        ("degraded", "package_version"),
                    )
                    if key in found
                ),
                "check_failed",
            )
        rows.append(check(ident, record["name"], status, detail, code, **base))
    return rows


def database(path: Path) -> dict:
    name, started = "Database", perf_counter()
    try:
        if path.is_symlink() or path.is_junction():
            raise OSError("invalid database entry")
        connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            saved = connection.execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
            intact = connection.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok"
        finally:
            connection.close()
    except sqlite3.DatabaseError as error:
        damaged = getattr(error, "sqlite_errorname", "") in ("SQLITE_CORRUPT", "SQLITE_NOTADB")
        code = "database_corrupt" if damaged else "not_ready"
        return check("database", name, "failed", "Could not be read", code)
    except OSError:
        return check("database", name, "failed", "Could not be opened", "not_ready")
    latency = round((perf_counter() - started) * 1000, 2)
    if not intact:
        return check("database", name, "failed", "Integrity check failed", "database_corrupt")
    if saved != SCHEMA_VERSION:
        detail = f"Schema {saved}, expected {SCHEMA_VERSION}"
        return check("database", name, "failed", detail, "schema_mismatch")
    return check(
        "database", name, "ok", f"Schema {saved}, integrity check passed", latency_ms=latency
    )


def disk(root: Path) -> dict:
    try:
        usage = disk_usage(root)
    except OSError:
        return check("disk", "Disk space", "unknown", "Could not be measured")
    detail = f"{usage.free / GIB:.1f} GiB free of {usage.total / GIB:.0f} GiB"
    if usage.free >= LOW_DISK:
        return check("disk", "Disk space", "ok", detail)
    status = "failed" if usage.free < CRITICAL_DISK else "degraded"
    return check("disk", "Disk space", status, detail, "low_disk")


def memory() -> dict:
    values = host_memory()
    if values is None:
        return check("memory", "Computer memory", "unknown", "Could not be measured")
    total, available = values
    used = 100 * (1 - available / total)
    detail = f"{available / GIB:.1f} GiB available of {total / GIB:.1f} GiB"
    if used >= LOW_MEMORY_PERCENT:
        return check("memory", "Computer memory", "degraded", detail, "low_memory")
    return check("memory", "Computer memory", "ok", detail)


def runs(root: Path, active: str | None = None) -> dict:
    """Outcome counts and measured use of the latest local reconstruction runs, without run IDs."""
    paths = []
    for path in (root / "generation").glob("*/*/run.json"):
        try:
            paths.append((path.stat().st_mtime, path))
        except OSError:
            continue
    outcomes, reasons = Counter(), Counter()
    seconds, cpu, peaks = [], [], []
    inspected = 0
    for _, path in sorted(paths, reverse=True)[:RUNS]:
        try:
            record = json.loads(path.read_text("utf-8"))
            status = record["status"]
        except (OSError, ValueError, KeyError, TypeError):
            outcomes["unreadable"] += 1
            continue
        inspected += 1
        if status == "processing" and path.parent.name != active:
            status = "interrupted"
        outcomes[status] += 1
        if status in ("failed", "interrupted"):
            reasons[record.get("cause") or record.get("reason") or status] += 1
        if isinstance(record.get("elapsed_seconds"), int | float):
            seconds.append(record["elapsed_seconds"])
        used = record.get("resources")
        if isinstance(used, dict):
            if isinstance(used.get("cpu_seconds"), int | float):
                cpu.append(used["cpu_seconds"])
            if isinstance(used.get("peak_rss_bytes"), int):
                peaks.append(used["peak_rss_bytes"])
    return {
        "saved": len(paths),
        "inspected": inspected,
        "outcomes": dict(outcomes),
        "median_seconds": round(median(seconds), 2) if seconds else None,
        "max_seconds": max(seconds, default=None),
        "median_cpu_seconds": round(median(cpu), 2) if cpu else None,
        "max_peak_rss_bytes": max(peaks, default=None),
        "measured": len(peaks),
        "failures": [{"count": n, **explain(code)} for code, n in reasons.most_common()],
    }


def overall(rows: list[dict]) -> str:
    states = {row["status"] for row in rows}
    if "failed" in states:
        return "failed"
    return "degraded" if states & {"degraded", "unknown"} else "ok"
