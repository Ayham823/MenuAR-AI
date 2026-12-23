"""Check this installation and explain saved errors, also when the workspace cannot start.

Read-only. Examples:
  python -m backend.diagnose                 health of the store, engines, disk and memory
  python -m backend.diagnose --deep          also import every engine package
  python -m backend.diagnose --errors        latest logged problems
  python -m backend.diagnose --request ID    everything logged for one request ID
"""

import argparse
import json
from pathlib import Path

from backend import health
from backend.diagnostics import explain
from backend.oplog import DIRECTORY, read_entries

PROBLEM_LEVELS = ("WARNING", "ERROR", "CRITICAL")


def is_problem(entry: dict) -> bool:
    status = entry.get("status")
    return (
        entry.get("level") in PROBLEM_LEVELS
        or (isinstance(status, int) and status >= 500)
        or status == "failed"
    )


def log_entries(state: Path, request: str | None, limit: int) -> list[dict]:
    found = [
        entry
        for entry in read_entries(state / DIRECTORY)
        if (entry.get("request_id") == request if request else is_problem(entry))
    ][-limit:]
    for entry in found:
        code = entry.get("code") or entry.get("cause") or entry.get("reason")
        if code:
            entry["problem"] = explain(code)
    return found


def report(state: Path, deep: bool) -> dict:
    packages = [*health.packages(deep), health.blender()]
    if state.is_dir():
        services = [health.database(state / "menuar.sqlite3"), health.disk(state)]
    else:
        services = [health.check("state", "Workspace folder", "off", "Not created yet")]
    services.append(health.memory())
    engines = health.engines(packages)
    return {
        "status": health.overall([*services, *engines]),
        "services": services,
        "engines": engines,
        "packages": packages,
        "runs": health.runs(state),
    }


def show(result: dict) -> None:
    print(f"Overall: {result['status']}")
    for group in ("services", "engines", "packages"):
        print(f"\n{group.capitalize()}")
        for row in result[group]:
            label = f"{row['id']} {row['name']}" if group == "engines" else row["name"]
            print(f"  {row['status']:<14}{label}: {row['detail']}")
            if "problem" in row:
                print(f"{'':16}Cause: {row['problem']['cause']}")
                print(f"{'':16}Next step: {row['problem']['action']}")
    runs = result["runs"]
    print(f"\nReconstruction runs: {runs['saved']} saved, {runs['outcomes']}")
    for item in runs["failures"]:
        print(f"  {item['count']} x {item['code']}: {item['cause']} {item['action']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--state", type=Path, default=Path(".local/menuar-workspace"))
    parser.add_argument("--deep", action="store_true", help="import every engine package")
    parser.add_argument("--errors", action="store_true", help="show the latest logged problems")
    parser.add_argument("--request", help="show the log of one request ID")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.errors or args.request:
        entries = log_entries(args.state, args.request, args.limit)
        if not entries and not args.json:
            print("Nothing logged for this search.")
        for entry in entries:
            print(json.dumps(entry, ensure_ascii=not args.json, sort_keys=False))
        return 0
    result = report(args.state, args.deep)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        show(result)
    return 1 if result["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
