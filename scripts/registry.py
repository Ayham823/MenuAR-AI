"""One read-only view of every level, report, engine version, trial, delivery and data version.

It joins the records the project already keeps and copies no values. ``verify`` checks that each
recorded commit can still be fetched and still holds the record. ``bundle`` saves the complete Git
history, including unmerged branches, as one file in the private data folder.

Examples:
  python -m scripts.registry list
  python -m scripts.registry show L16-surface-v2-nutrition5k-bread
  python -m scripts.registry verify --fetch
  python -m scripts.registry bundle
"""

import argparse
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from backend import engine_catalog
from scripts import data_versions, levels
from scripts.sync_data import DATA, ROOT, deliveries, read_registry

BRANCH_RECORDS = ROOT / "evaluation" / "branch-records.json"
MAIN = "origin/main"
COMMIT = re.compile("[0-9a-f]{40}")
BLOB = "https://github.com/Ayham823/MenuAR-AI/blob/main/"


def git(*args: str, cwd: Path | None = None) -> str | None:
    """Output of a Git command, or None when Git refuses."""
    result = subprocess.run(
        ["git", *args], cwd=cwd or ROOT, capture_output=True, text=True, encoding="utf-8"
    )
    return None if result.returncode else result.stdout.strip()


def branch_records(path: Path = BRANCH_RECORDS) -> dict:
    book = json.loads(path.read_text("utf-8"))
    if book["format"] != "menuar.branch-records.v1":
        raise ValueError("unknown branch record format")
    for record in [*book["levels"], *book["reports"]]:
        if not COMMIT.fullmatch(record["recorded_at"]) or record.get("path", "").startswith("-"):
            raise ValueError(f"invalid branch record: {record['id']}")
    return book


def branch_level(record: dict) -> dict | None:
    """The full level entry as saved at its own commit, or None if that is not available."""
    if git("cat-file", "-e", f"{record['recorded_at']}:evaluation/levels.json") is None:
        return None
    return levels.load_at(record["recorded_at"], ROOT).get(record["id"])


def engine_revisions() -> dict[str, tuple[str, list[str]]]:
    """Pinned commits of the engine versions, with the files taken from each."""
    return {
        name: (engine.commit, list(engine.sources))
        for name, engine in engine_catalog.load().items()
    }


def trials(data: Path) -> list[dict]:
    """Saved Playground trials on this computer, failures included."""
    rows = []
    for path in sorted((data / "playground").glob("*/trial.json")):
        try:
            record = json.loads(path.read_text("utf-8"))
            for engine, trial in record["trials"].items():
                rows.append(
                    {
                        "id": f"trial-{record['id']}-{engine}",
                        "kind": "trial",
                        "outcome": trial["status"],
                        "engine_version": engine,
                        "commit": trial["commit"],
                        "where": "this computer",
                        "inputs": [photo["input_sha256"] for photo in record["photos"]],
                        "reason": trial.get("reason"),
                        "files": trial.get("files", {}),
                    }
                )
        except (OSError, ValueError, KeyError, TypeError):
            rows.append({"id": path.parent.name, "kind": "trial", "outcome": "unreadable"})
    return rows


def collect(data: Path = DATA) -> list[dict]:
    """Every record with its kind, outcome, exact commit and place."""
    rows = []
    for ident, level in levels.load().items():
        rows.append(
            {
                "id": ident,
                "kind": "level",
                "outcome": level["outcome"],
                "commit": level["commit"],
                "where": "main",
                "rerun": level["reproduce"] is not None,
                "engine_version": level.get("experiment", {}).get("engine_version"),
                "sources": level["sources"],
            }
        )
    book = branch_records()
    for record in book["levels"]:
        level = branch_level(record)
        rows.append(
            {
                "id": record["id"],
                "kind": "branch level",
                "outcome": level["outcome"] if level else "not fetched",
                "commit": level["commit"] if level else None,
                "where": record["branch"],
                "recorded_at": record["recorded_at"],
                "rerun": bool(level and level["reproduce"]),
                "sources": level["sources"] if level else [],
            }
        )
    for record in book["reports"]:
        rows.append(
            {
                "id": record["id"],
                "kind": "report",
                "outcome": "recorded",
                "commit": record["recorded_at"],
                "where": record["branch"],
                "recorded_at": record["recorded_at"],
                "sources": [record["path"]],
            }
        )
    for ident, engine in engine_catalog.load().items():
        rows.append(
            {
                "id": ident,
                "kind": "engine",
                "outcome": engine.result,
                "commit": engine.commit,
                "where": f"configs/engines/{ident}.json",
                "sources": list(engine.sources),
            }
        )
    rows += trials(data)
    local = read_registry(data)["deliveries"]
    for item in deliveries():
        rows.append(
            {
                "id": item["version"],
                "kind": "delivery",
                "outcome": "restored here" if item["version"] in local else "on Drive",
                "commit": item.get("source_commit"),
                "where": item["drive_folder"],
            }
        )
    for entry in data_versions.load()["versions"]:
        rows.append(
            {
                "id": f"{entry['collection']}@{entry['version']}",
                "kind": "data version",
                "outcome": f"{entry['files']} files",
                "commit": None,
                "where": "private DVC store",
                "parents": entry["parents"],
            }
        )
    return rows


def available(commit: str, fetch: bool) -> bool:
    # These values come from files and reach Git as arguments: accept nothing but a full commit.
    if commit != MAIN and not COMMIT.fullmatch(commit):
        return False
    if git("cat-file", "-e", commit + "^{commit}") is not None:
        return True
    return fetch and git("fetch", "--quiet", "origin", commit) is not None


def place(commit: str) -> str:
    """Whether a commit is safe in main or depends on a branch that could be deleted."""
    if git("merge-base", "--is-ancestor", commit, MAIN) is not None:
        return "main"
    found = git("branch", "-r", "--contains", commit, "--format=%(refname:short)")
    return "branch only" if found else "no branch"


def verify(fetch: bool = False) -> list[dict]:
    """Check every historical commit and that the record or file is still inside it."""
    rows = []

    def check(ident: str, commit: str, files: list[str], present: bool = True) -> None:
        if not available(commit, fetch):
            rows.append({"id": ident, "commit": commit, "ok": False, "problem": "not available"})
            return
        missing = [f for f in files if git("cat-file", "-e", f"{commit}:{f}") is None]
        row = {
            "id": ident,
            "commit": commit,
            "ok": not missing and present,
            "kept_by": place(commit),
        }
        if missing or not present:
            row["problem"] = "missing: " + (", ".join(missing) or "ledger entry")
        rows.append(row)

    for ident, level in levels.load().items():
        check(ident, level["commit"], ["uv.lock"])
        for source in level["sources"]:
            if source.startswith(BLOB):
                check(f"{ident} source", MAIN, [source.removeprefix(BLOB)])
    book = branch_records()
    for record in book["levels"]:
        if not available(record["recorded_at"], fetch):
            check(record["id"], record["recorded_at"], [])
            continue
        level = branch_level(record)
        files = [s.removeprefix(BLOB) for s in (level or {}).get("sources", []) if BLOB in s]
        check(record["id"], record["recorded_at"], ["uv.lock", *files], level is not None)
        if level:
            check(f"{record['id']} code", level["commit"], ["uv.lock"])
    for record in book["reports"]:
        check(record["id"], record["recorded_at"], [record["path"]])
    for name, (commit, files) in engine_revisions().items():
        check(f"engine {name}", commit, files)
    return rows


def bundle(data: Path = DATA, repository: Path | None = None) -> dict:
    """Save all branches and tags in one verified file. Earlier files are kept.

    The file is shared with the team, so work that was never pushed stops it.
    """
    if git("rev-parse", "--is-shallow-repository", cwd=repository) != "false":
        raise ValueError("this clone has no complete history; run git fetch --unshallow")
    unpushed = git(
        "rev-list", "--count", "--branches", "--tags", "--not", "--remotes", cwd=repository
    )
    if unpushed != "0":
        raise ValueError(f"{unpushed} local commits were never pushed; push them first")
    folder = data / "git-history"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"menuar-ai-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.bundle"
    if (
        git("bundle", "create", str(target), "--branches", "--remotes", "--tags", cwd=repository)
        is None
    ):
        raise ValueError("git could not write the history file")
    if git("bundle", "verify", str(target), cwd=repository) is None:
        raise ValueError(f"the history file did not verify: {target}")
    heads = git("bundle", "list-heads", str(target), cwd=repository) or ""
    return {"file": str(target), "bytes": target.stat().st_size, "refs": len(heads.splitlines())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="every record on one page")
    commands.add_parser("show", help="one record in full").add_argument("id")
    commands.add_parser("verify", help="check every recorded commit").add_argument(
        "--fetch", action="store_true", help="get missing commits from GitHub"
    )
    commands.add_parser("bundle", help="save the complete Git history as one file")
    args = parser.parse_args()
    failed = False
    try:
        if args.command == "bundle":
            result = bundle()
            lines = [f"Saved {result['refs']} refs, {result['bytes']} bytes: {result['file']}"]
        elif args.command == "verify":
            result = verify(args.fetch)
            failed = not all(row["ok"] for row in result)
            lines = [
                f"{'OK ' if row['ok'] else 'BAD'} {row['commit'][:9]:<12} "
                f"{row.get('kept_by', '-'):<12} {row['id']} {row.get('problem', '')}".rstrip()
                for row in result
            ]
            loose = {row["commit"] for row in result if row.get("kept_by") != "main"}
            lines.append(
                f"{len(result)} checks, {len(loose)} commits not in main: keep their branches."
            )
        else:
            result = collect()
            if args.command == "show":
                result = [row for row in result if row["id"] == args.id]
                if not result:
                    raise ValueError(f"unknown record: {args.id}")
                for record in branch_records()["levels"]:
                    if record["id"] == args.id and (level := branch_level(record)):
                        result[0]["saved"] = level
                if args.id in (main_levels := levels.load()):
                    result[0]["saved"] = main_levels[args.id]
                if args.id in (engines := engine_catalog.load()):
                    result[0]["saved"] = engine_catalog.record(engines[args.id])
                lines = [json.dumps(result[0], indent=2, ensure_ascii=False)]
            else:
                lines = [
                    f"{row['kind']:<13} {row['outcome']:<14} {(row.get('commit') or '-')[:9]:<10} "
                    f"{row['id']}"
                    for row in result
                ]
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"NOT OK: {error}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else "\n".join(lines))
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
