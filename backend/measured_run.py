"""Run a Python module in this process and save its CPU time, wall time and peak memory.

Usage: python -m backend.measured_run RECEIPT.json MODULE [ARGS...]

The measurement covers this one process. A process that is killed leaves no receipt, and its use
stays unknown.
"""

import json
import runpy
import sys
from pathlib import Path
from time import perf_counter, process_time

from training.resources import peak_rss_bytes


def read(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    receipt, module = Path(sys.argv[1]).resolve(), sys.argv[2]
    sys.argv = sys.argv[2:]
    started = perf_counter()
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    finally:
        try:
            peak = peak_rss_bytes()
        except (ImportError, OSError):
            peak = None
        result = {
            "wall_seconds": round(perf_counter() - started, 3),
            "cpu_seconds": round(process_time(), 3),
            "peak_rss_bytes": peak,
        }
        try:
            receipt.write_text(json.dumps(result), "utf-8")
        except OSError:
            pass


if __name__ == "__main__":
    main()
