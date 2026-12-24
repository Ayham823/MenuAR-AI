"""List, show, compare, register and reproduce preserved MenuAR AI development levels.

Early levels are in ``evaluation/levels.json``. Each new level is one file in ``evaluation/levels``
named by its number, so Git refuses to merge two branches that use the same number. ``show`` and
``compare`` read saved results only and never recompute. ``reproduce`` runs a level's recorded command at its pinned commit in a new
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
from collections.abc import Iterable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from scripts.resume import uv_command

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "evaluation" / "levels.json"
BRANCH_RECORDS = ROOT / "evaluation" / "branch-records.json"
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


NUMBER = re.compile(r"L(\d{2}|[1-9]\d{2,3})-[a-z0-9]+(-[a-z0-9]+)*")
FILE = re.compile(r"L(\d{2}|[1-9]\d{2,3})\.json")
# Two pairs of early branches used the same numbers. Their IDs stay; no other number is shared.
SHARED = {
    15: {"L15-real-food-matching-sweep", "L15-surface-v1-nutrition5k-bread"},
    16: {"L16-learned-matching-aliked-lightglue", "L16-surface-v2-nutrition5k-bread"},
}
DIGEST = re.compile(r"[0-9a-f]{64}")
# Optional record of how a result was made, so that two levels can be compared fairly.
EXPERIMENT = {
    "engine_version": str,
    "trial": str,
    "inputs": list,
    "source_sha256": dict,
    "options": dict,
    "environment": dict,
    "artifacts": dict,
    "resources": dict,
    "compared_with": list,
    "conclusion": str,
}
_loaded: dict[Path, tuple[tuple, dict[str, dict]]] = {}


def number(ident: str) -> int:
    """The number of a level ID, or 0 for an ID without one."""
    match = NUMBER.fullmatch(ident)
    return int(match[1]) if match else 0


def clashes(idents: Iterable[str]) -> dict[int, list[str]]:
    """Numbers used by more than one level, apart from the two historical pairs."""
    found: dict[int, set[str]] = {}
    for ident in idents:
        found.setdefault(number(ident), set()).add(ident)
    found.pop(0, None)
    return {
        value: sorted(names)
        for value, names in found.items()
        if len(names) > 1 and not names <= SHARED.get(value, set())
    }


def check_experiment(ident: str, experiment: object) -> None:
    if not isinstance(experiment, dict) or not experiment:
        raise ValueError(f"experiment must be an object: {ident}")
    for key, value in experiment.items():
        if key not in EXPERIMENT or not isinstance(value, EXPERIMENT[key]):
            raise ValueError(f"unknown or invalid experiment field {key}: {ident}")
    digests = [*experiment.get("source_sha256", {}).values()]
    digests += experiment.get("artifacts", {}).values()
    for item in experiment.get("inputs", []):
        if not isinstance(item, dict) or not item.get("name") or "sha256" not in item:
            raise ValueError(f"every experiment input needs a name and a SHA-256: {ident}")
        digests += [value for key, value in item.items() if key.endswith("sha256")]
    if not all(isinstance(value, str) and DIGEST.fullmatch(value) for value in digests):
        raise ValueError(f"experiment digests must be SHA-256: {ident}")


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
        if "experiment" in level:
            check_experiment(ident, level["experiment"])
        levels[ident] = level
    return levels


def _order(name: str) -> tuple[int, str]:
    match = FILE.fullmatch(name)
    return (int(match[1]) if match else 0, name)


def _files(path: Path) -> list[os.DirEntry]:
    """The files of the levels that are saved beside a ledger, in level order."""
    try:
        with os.scandir(path.with_suffix("")) as folder:
            found = [item for item in folder if item.name.endswith(".json")]
    except FileNotFoundError:
        return []
    return sorted(found, key=lambda item: _order(item.name))


def _merge(ledger: str, files: list[tuple[str, str]]) -> dict[str, dict]:
    entries = json.loads(ledger)["levels"]
    for name, text in files:
        entry = json.loads(text)
        ident = str(entry.get("id")) if isinstance(entry, dict) else ""
        if not number(ident) or f"{ident.partition('-')[0]}.json" != name:
            raise ValueError(f"level file name and number differ: {name}")
        entries.append(entry)
    return validate(entries)


def load(path: Path = LEDGER) -> dict[str, dict]:
    """Load and validate every level; return levels by ID in recorded order.

    Unchanged files are read once. Copy a level before changing it.
    """
    files = _files(path)
    info = path.stat()
    signature = (
        (info.st_mtime_ns, info.st_size),
        *((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files),
    )
    known = _loaded.get(path)
    if known is None or known[0] != signature:
        texts = [(item.name, Path(item.path).read_text("utf-8")) for item in files]
        known = _loaded[path] = (signature, _merge(path.read_text("utf-8"), texts))
    return dict(known[1])


def load_at(revision: str, repository: Path = ROOT) -> dict[str, dict]:
    """The levels as saved at a commit or branch, from both places."""
    if revision.startswith("-"):
        raise ValueError(f"invalid revision: {revision}")
    folder = LEDGER.with_suffix("").relative_to(ROOT).as_posix()
    listed = _git("ls-tree", "--name-only", revision, f"{folder}/", cwd=repository).splitlines()
    names = [name.rpartition("/")[2] for name in listed if name.endswith(".json")]
    return _merge(
        _git("show", f"{revision}:{folder}.json", cwd=repository),
        [
            (name, _git("show", f"{revision}:{folder}/{name}", cwd=repository))
            for name in sorted(names, key=_order)
        ],
    )


def used_numbers() -> dict[int, set[str]]:
    """Level numbers on every branch known to this clone, with the IDs that use them.

    A level file on another branch appears by its number only, such as ``L20``.
    """
    used: dict[int, set[str]] = {}
    records = json.loads(BRANCH_RECORDS.read_text("utf-8"))["levels"]
    for ident in [*load(), *(record["id"] for record in records)]:
        used.setdefault(number(ident), set()).add(ident)
    refs = _git(
        "for-each-ref", "--format=%(objectname) %(objecttype)", "refs/heads", "refs/remotes"
    )
    commits = {line.split()[0] for line in refs.splitlines() if line.endswith(" commit")}
    folder = LEDGER.with_suffix("").relative_to(ROOT).as_posix()
    wanted = "".join(f"{commit}:{folder}{end}\n" for commit in commits for end in (".json", ""))
    objects = {
        tuple(line.split()[:2])
        for line in _git("cat-file", "--batch-check", stdin=wanted).splitlines()
        if not line.endswith(" missing")
    }
    for item, kind in objects:
        if kind == "blob":
            idents = [level["id"] for level in json.loads(_git("cat-file", "-p", item))["levels"]]
            found = [(number(ident), ident) for ident in idents]
        else:
            names = _git("ls-tree", "--name-only", item).splitlines()
            found = [(_order(name)[0], name[:-5]) for name in names]
        for value, ident in found:
            used.setdefault(value, set()).add(ident)
    used.pop(0, None)
    return used


def register(
    entry: dict,
    path: Path = LEDGER,
    check_commit: bool = True,
    used: dict[int, set[str]] | None = None,
) -> str:
    """Save one new level as its own file; earlier levels stay unchanged.

    ``used`` holds the numbers taken on other branches, from ``used_numbers``.
    """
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
    levels = load(path)
    validate([*levels.values(), entry])
    ident = entry["id"]
    if not number(ident):
        raise ValueError("a new level ID looks like L20-short-name")
    taken = {other for other in levels if number(other) == number(ident)}
    taken |= (used or {}).get(number(ident), set()) - {ident}
    if taken:
        raise ValueError(f"number {number(ident)} is used by {', '.join(sorted(taken))}")
    unknown = set(entry.get("experiment", {}).get("compared_with", [])) - set(levels)
    if unknown:
        raise ValueError(f"compared with unknown levels: {', '.join(sorted(unknown))}")
    if check_commit:
        try:
            _git("cat-file", "-e", entry["commit"] + "^{commit}")
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError(f"commit is not in this repository: {entry['commit']}") from error
    text = json.dumps(entry, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    folder = path.with_suffix("")
    folder.mkdir(exist_ok=True)
    with (folder / f"{ident.partition('-')[0]}.json").open(
        "x", encoding="utf-8", newline="\n"
    ) as handle:
        handle.write(text)
    return ident


def _portable(value: object) -> bool:
    """False for a text that names a folder of this computer."""
    return not (isinstance(value, str) and re.match(r"[A-Za-z]:[\\/]|/|\\\\", value))


def from_trial(record: dict, engine: str, ident: str, **described) -> dict:
    """A level entry from a saved Playground trial, failed trials included.

    Measured values, digests and settings come from the trial. The author still states the
    classification, the outcome, the limitations and the sources.
    """
    from backend.engine_catalog import load as engine_versions

    trial = record["trials"].get(engine)
    if trial is None:
        raise ValueError(f"trial {record['id']} did not run {engine}")
    if trial["status"] not in {"succeeded", "failed"}:
        raise ValueError(f"trial {record['id']} is not finished: {trial['status']}")
    if trial["status"] == "failed" and described["outcome"] == "positive":
        raise ValueError("a failed trial cannot have a positive outcome")
    metrics = {
        name: {"value": value, "unit": None}
        for name, value in (trial.get("metrics") or {}).items()
        if isinstance(value, (int, float))
    }
    metrics["status"] = {"value": trial["status"], "unit": None}
    if trial.get("reason"):
        metrics["reason"] = {"value": trial["reason"], "unit": None}
    metrics["seconds"] = {"value": trial["seconds"], "unit": "s"}
    experiment = {
        "engine_version": engine,
        "trial": record["id"],
        "inputs": [
            {key: photo[key] for key in ("name", "sha256", "input_sha256")}
            for photo in record["photos"]
        ],
        "source_sha256": trial.get("sources", {}),
        "options": {k: v for k, v in (trial.get("options") or {}).items() if _portable(v)},
        "environment": record.get("environment", {}),
        "artifacts": {kind: item["sha256"] for kind, item in trial.get("files", {}).items()},
        "resources": trial.get("resources") or {"wall_seconds": trial["seconds"]},
        "compared_with": described.pop("compared_with", []),
    }
    versions = engine_versions()
    return {
        "id": ident,
        "title": described["title"],
        "stage": described["stage"],
        "engines": list(versions[engine].engines) if engine in versions else [],
        "classification": described["classification"],
        "outcome": described["outcome"],
        "commit": trial["commit"],
        "sources": described["sources"],
        "reproduce": None,
        "reproduce_note": f"Run {engine} in the Playground on the same photos. The input digests "
        "are in this record. The photos are kept with the private trial.",
        "metrics": metrics,
        "limitations": described["limitations"],
        "experiment": {key: value for key, value in experiment.items() if value},
    }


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


def _git(*args: str, cwd: Path = ROOT, stdin: str | None = None) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, encoding="utf-8", input=stdin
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
    new = commands.add_parser("register", help="save one new level from a JSON file")
    new.add_argument("entry", type=Path)
    commands.add_parser("next", help="first level number that no known branch uses")
    draft = commands.add_parser("draft", help="write a level entry from a saved Playground trial")
    draft.add_argument("trial", type=Path, help="trial.json of the trial")
    draft.add_argument("engine", help="engine version inside the trial")
    draft.add_argument("output", type=Path, help="new JSON file for the entry")
    draft.add_argument("--name", required=True, help="short name after the level number")
    draft.add_argument("--title", required=True)
    draft.add_argument("--stage", required=True)
    draft.add_argument("--classification", required=True, choices=sorted(CLASSES))
    draft.add_argument("--outcome", required=True, choices=sorted(OUTCOMES))
    draft.add_argument("--limitations", required=True)
    draft.add_argument("--source", action="append", default=[], dest="sources")
    draft.add_argument("--compare", action="append", default=[], dest="compared_with")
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
            entry = json.loads(args.entry.read_text("utf-8"))
            result = {"registered": register(entry, used=used_numbers())}
            folder = LEDGER.with_suffix("").relative_to(ROOT).as_posix()
            text = f"Registered {result['registered']} in {folder}"
        elif args.command == "next":
            result = {"next": max(used_numbers(), default=0) + 1}
            text = f"L{result['next']:02d}"
        elif args.command == "draft":
            ident = f"L{max(used_numbers(), default=0) + 1:02d}-{args.name}"
            described = {
                key: getattr(args, key)
                for key in (
                    *("title", "stage", "classification", "outcome", "limitations"),
                    *("sources", "compared_with"),
                )
            }
            saved = json.loads(args.trial.read_text("utf-8"))
            result = from_trial(saved, args.engine, ident, **described)
            validate([result])
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
            text = f"Wrote {ident} to {args.output}. Check it, then use: register {args.output}"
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
