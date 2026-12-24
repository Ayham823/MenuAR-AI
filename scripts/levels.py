"""List, show, compare and reproduce preserved MenuAR AI development levels.

The ledger is ``evaluation/levels.json``. ``show`` and ``compare`` read saved results only and
never recompute. ``reproduce`` runs a level's recorded command at its pinned commit in a new
isolated worktree (or the current checkout with ``--current``), stores the output and a
receipt under a new directory, and checks every recorded metric.
"""

import argparse
import json
import math
import os
import platform
import re
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from scripts.resume import uv_command

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "evaluation" / "levels.json"
CLASSES = {"authored", "real_reported", "real_verified", "external_replica", "inferred", "unknown"}
OUTCOMES = {"positive", "negative", "mixed"}


REQUIRED = (
    "id",
    "title",
    "stage",
    "engines",
    "classification",
    "outcome",
    "commit",
    "sources",
    "reproduce",
    "metrics",
    "limitations",
)
STAGE = re.compile(r"S(0[1-9]|[12][0-9]|3[0-5])")
ENGINE = re.compile(r"E0[1-8]")


def validate(entries: list[dict]) -> dict[str, dict]:
    """Validate ledger entries; return levels by ID in recorded order."""
    levels: dict[str, dict] = {}
    for level in entries:
        ident = level["id"]
        if ident in levels:
            raise ValueError(f"duplicate level: {ident}")
        if level["classification"] not in CLASSES or level["outcome"] not in OUTCOMES:
            raise ValueError(f"invalid classification or outcome: {ident}")
        if len(level["commit"]) != 40 or not level["metrics"]:
            raise ValueError(f"level needs a full commit and metrics: {ident}")
        if level["reproduce"] is None and not level.get("reproduce_note"):
            raise ValueError(f"non-reproducible level needs reproduce_note: {ident}")
        if level["reproduce"] is not None and not all(
            "path" in metric for metric in level["metrics"].values()
        ):
            raise ValueError(f"reproducible level metrics need output paths: {ident}")
        levels[ident] = level
    return levels


def load(path: Path = LEDGER) -> dict[str, dict]:
    """Load and validate the ledger; return levels by ID in recorded order."""
    return validate(json.loads(path.read_text("utf-8"))["levels"])


def register(entry: dict, path: Path = LEDGER, check_commit: bool = True) -> str:
    """Append one new level after the last one; earlier ledger bytes stay unchanged."""
    missing = [key for key in REQUIRED if key not in entry]
    if missing:
        raise ValueError(f"missing fields: {', '.join(missing)}")
    if not STAGE.fullmatch(entry["stage"]) or not all(
        ENGINE.fullmatch(engine) for engine in entry["engines"]
    ):
        raise ValueError("stage must be S01-S35 and engines E01-E08")
    if not all(
        isinstance(metric, dict) and "value" in metric for metric in entry["metrics"].values()
    ):
        raise ValueError("every metric needs a saved value")
    text = path.read_text("utf-8")
    validate([*json.loads(text)["levels"], entry])
    if check_commit:
        try:
            _git("cat-file", "-e", entry["commit"] + "^{commit}")
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError(f"commit is not in this repository: {entry['commit']}") from error
    end = text.rstrip().rfind("\n  ]")
    if end < 0 or text[:end].rstrip()[-1] != "}":
        raise ValueError("ledger layout not recognised; append by hand")
    block = json.dumps(entry, indent=2, ensure_ascii=False).replace("\n", "\n    ")
    updated = text[:end].rstrip() + ",\n    " + block + "\n  ]\n}\n"
    validate(json.loads(updated)["levels"])
    path.write_text(updated, "utf-8")
    return entry["id"]


def lookup(output: object, path: str) -> object:
    for key in path.split("."):
        if not isinstance(output, dict) or key not in output:
            raise KeyError(path)
        output = output[key]
    return output


def matches(expected: dict, actual: object) -> bool:
    value = expected["value"]
    if isinstance(value, float) and isinstance(actual, (int, float)):
        return math.isclose(actual, value, rel_tol=expected.get("rel_tol", 1e-9))
    return type(actual) is type(value) and actual == value


def check(level: dict, output: object) -> dict[str, dict]:
    """Compare a fresh output with every recorded metric of a level."""
    results = {}
    for name, metric in level["metrics"].items():
        try:
            actual = lookup(output, metric["path"])
        except KeyError:
            results[name] = {"expected": metric["value"], "actual": None, "match": False}
            continue
        results[name] = {
            "expected": metric["value"],
            "actual": actual,
            "match": matches(metric, actual),
        }
    return results


def compare(first: dict, second: dict) -> list[dict]:
    """Side-by-side saved metrics; units must agree for a comparison to be meaningful."""
    rows = []
    for name in dict.fromkeys([*first["metrics"], *second["metrics"]]):
        a, b = first["metrics"].get(name), second["metrics"].get(name)
        comparable = a is not None and b is not None and a.get("unit") == b.get("unit")
        rows.append(
            {
                "metric": name,
                "first": None if a is None else a["value"],
                "second": None if b is None else b["value"],
                "unit": (a or b).get("unit"),
                "comparable": comparable,
            }
        )
    return rows


def _git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _lock_digest(source: Path) -> str:
    return sha256((source / "uv.lock").read_bytes()).hexdigest()


def reproduce(level: dict, destination: Path, current: bool = False) -> dict:
    """Run a level's command in isolation and write output.json and receipt.json."""
    if level["reproduce"] is None:
        raise ValueError(f"{level['id']} is not reproducible here: {level['reproduce_note']}")
    destination = destination.absolute()
    destination.mkdir(parents=True, exist_ok=False)
    if current:
        source, commit = ROOT, _git("rev-parse", "HEAD")
    else:
        source, commit = destination / "source", level["commit"]
        _git("worktree", "add", "--detach", str(source), commit)
    scratch = destination / "scratch"
    args = [arg.replace("{out}", str(scratch)) for arg in level["reproduce"]["args"]]
    shared_lock = _lock_digest(source) == _lock_digest(ROOT)
    if shared_lock:
        command = [sys.executable, "-m", level["reproduce"]["module"], *args]
    else:
        command = [
            *uv_command(),
            *("run", "--locked", "python", "-m", level["reproduce"]["module"]),
            *args,
        ]
    started = datetime.now(UTC)
    try:
        run = subprocess.run(
            command,
            cwd=source,
            capture_output=True,
            text=True,
            env={
                **{k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"},
                "PYTHONPATH": str(source),
            },
        )
    finally:
        if not current:
            _git("worktree", "remove", "--force", str(source))
    (destination / "stdout.txt").write_text(run.stdout, "utf-8")
    (destination / "stderr.txt").write_text(run.stderr, "utf-8")
    try:
        output = json.loads(run.stdout)
    except ValueError:
        output = None
    metrics = check(level, output) if output is not None else {}
    receipt = {
        "level": level["id"],
        "classification": level["classification"],
        "commit": commit,
        "pinned_commit": level["commit"],
        "checkout": "current" if current else "pinned_worktree",
        "uv_lock_sha256": _lock_digest(ROOT) if shared_lock or current else None,
        "environment": "shared_lock" if shared_lock else "own_locked_sync",
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "command": [Path(command[0]).name, *command[1:]],
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "exit_code": run.returncode,
        "stdout_sha256": sha256(run.stdout.encode("utf-8")).hexdigest(),
        "metrics": metrics,
        "reproduced": run.returncode == 0
        and bool(metrics)
        and all(item["match"] for item in metrics.values()),
    }
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", "utf-8")
    return receipt


def _describe(level: dict) -> str:
    lines = [
        f"{level['id']}: {level['title']}",
        f"  stage {level['stage']}  engines {', '.join(level['engines']) or '-'}  "
        f"{level['classification']}  outcome {level['outcome']}",
        f"  commit {level['commit']}",
    ]
    for name, metric in level["metrics"].items():
        unit = f" {metric['unit']}" if metric.get("unit") else ""
        lines.append(f"  {name} = {metric['value']}{unit}")
    if level["reproduce"]:
        lines.append(f"  reproduce: python -m scripts.levels reproduce {level['id']}")
    else:
        lines.append(f"  reproduce: not here. {level['reproduce_note']}")
    lines.append(f"  limitations: {level['limitations']}")
    lines.extend(f"  source: {source}" for source in level["sources"])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("show").add_argument("level")
    pair = commands.add_parser("compare")
    pair.add_argument("first")
    pair.add_argument("second")
    again = commands.add_parser("reproduce")
    again.add_argument("level")
    again.add_argument("--into", type=Path, help="new directory (default .local/levels/...)")
    again.add_argument("--current", action="store_true", help="use this checkout, not the pin")
    new = commands.add_parser("register", help="append one new level from a JSON file")
    new.add_argument("entry", type=Path)
    args = parser.parse_args()
    levels = load()
    try:
        if args.command == "list":
            result = [
                {k: level[k] for k in ("id", "title", "stage", "classification", "outcome")}
                for level in levels.values()
            ]
            text = "\n".join(
                f"{row['id']:40} {row['stage']:4} {row['classification']:13} {row['outcome']}"
                for row in result
            )
        elif args.command == "register":
            result = {"registered": register(json.loads(args.entry.read_text("utf-8")))}
            text = f"Registered {result['registered']} in {LEDGER.relative_to(ROOT)}"
        elif args.command == "show":
            result = levels[args.level]
            text = _describe(result)
        elif args.command == "compare":
            first, second = levels[args.first], levels[args.second]
            result = compare(first, second)
            text = "\n".join(
                f"{row['metric']:36} {row['first']!s:>14} {row['second']!s:>14} "
                f"{row['unit'] or '':10}{'' if row['comparable'] else ' (not comparable)'}"
                for row in result
            )
            if first["classification"] != second["classification"]:
                text += "\nWARNING: different evidence classifications"
        else:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            into = args.into or ROOT / ".local" / "levels" / f"{args.level}-{stamp}"
            result = reproduce(levels[args.level], into, args.current)
            text = json.dumps(result, indent=2) + f"\nSaved under {into}"
    except KeyError as error:
        parser.exit(2, f"unknown level: {error}\n")
    except (ValueError, FileExistsError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2) if args.json else text)
    if args.command == "reproduce" and not result["reproduced"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
