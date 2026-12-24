"""Run the test modules side by side, each in its own process. Same tests, less waiting.

Examples:
  python -m scripts.test_parallel
  python -m scripts.test_parallel --workers 3 test_levels test_playground
"""

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
RAN = re.compile(r"^Ran (\d+) tests? in", re.M)
SKIPPED = re.compile(r"^(?:OK|FAILED) \(.*skipped=(\d+)", re.M)


def run(module: str, logs: Path) -> dict:
    started = monotonic()
    paths = [str(TESTS), str(ROOT), os.environ.get("PYTHONPATH", "")]
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(filter(None, paths)),
        "PYTHONIOENCODING": "utf-8",
    }
    log = logs / f"{module}.log"
    with log.open("wb") as output:
        code = subprocess.run(
            [sys.executable, "-m", "unittest", module],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
        ).returncode
    text = log.read_text("utf-8", "replace")
    ran, skipped = RAN.search(text), SKIPPED.search(text)
    return {
        "module": module,
        "ok": code == 0 and ran is not None,
        "tests": int(ran[1]) if ran else 0,
        "skipped": int(skipped[1]) if skipped else 0,
        "seconds": round(monotonic() - started, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("modules", nargs="*", help="default: every module in tests")
    parser.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--logs", type=Path, default=ROOT / ".local" / "test-logs")
    args = parser.parse_args()
    known = {path.stem for path in TESTS.glob("test_*.py")}
    modules = args.modules or sorted(known)
    if unknown := sorted(set(modules) - known):
        parser.error(f"unknown test modules: {', '.join(unknown)}")
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    args.logs.mkdir(parents=True, exist_ok=True)
    timing = args.logs / "seconds.json"
    try:
        seconds = json.loads(timing.read_text("utf-8"))
    except (OSError, ValueError):
        seconds = {}
    modules.sort(key=lambda name: -seconds.get(name, 1e9))
    started = monotonic()
    with ThreadPoolExecutor(args.workers) as pool:
        rows = []
        for row in pool.map(lambda name: run(name, args.logs), modules):
            rows.append(row)
            if not row["ok"]:
                print(f"FAILED {row['module']}: {args.logs / row['module']}.log", flush=True)
    seconds |= {row["module"]: row["seconds"] for row in rows}
    timing.write_text(json.dumps(seconds, indent=2, sort_keys=True) + "\n", "utf-8")
    failed = sum(not row["ok"] for row in rows)
    print(
        f"{sum(row['tests'] for row in rows)} tests in {len(rows)} modules, "
        f"{sum(row['skipped'] for row in rows)} skipped, {failed} modules failed, "
        f"{monotonic() - started:.0f} s with {args.workers} workers"
    )
    raise SystemExit(int(failed > 0))


if __name__ == "__main__":
    main()
