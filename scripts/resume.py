"""Report where MenuAR AI stands and which queue item to continue ("أكمل العمل").

Read-only by default. It fetches the remote, inspects the local checkout, open pull requests,
CI and the single execution queue in NEXT_WORK.md, optionally verifies an approved Drive
delivery folder against committed pins, and names the next unclaimed task.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "Ayham823/MenuAR-AI"
PINS = ROOT / "configs" / "drive-deliveries.json"
BUNDLE = "bundle"
QUEUE_HEADING = "## Execution queue"
DONE = "done"
READY = "ready"
IN_PROGRESS = "in progress"
QUEUE_ID = re.compile(r"Q\d+")
CHECKS = (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("python", "-m", "unittest", "discover", "-s", "tests"),
)


def parse_queue(text: str) -> list[dict]:
    """Return queue rows from the NEXT_WORK.md execution queue table."""
    rows: list[dict] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == QUEUE_HEADING
            continue
        if not inside or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not QUEUE_ID.fullmatch(cells[0]):
            continue
        depends = QUEUE_ID.findall(cells[3])
        rows.append(
            {
                "id": cells[0],
                "work": cells[1],
                "state": cells[2],
                "depends": depends,
                "entry": cells[4] if len(cells) > 4 else "",
            }
        )
    return rows


def claims(
    pulls: list[dict], branches: list[str], merged: list[str] | tuple = ()
) -> dict[str, list[str]]:
    """Map queue IDs to the open PRs or unmerged remote branches that claim them.

    A remote branch whose tip is already in origin/main is finished work, not an active claim.
    """
    found: dict[str, list[str]] = {}
    pattern = re.compile(r"(?<![a-z0-9])q(\d+)(?![0-9])", re.IGNORECASE)
    for pull in pulls:
        for text in (pull["title"], pull["branch"]):
            for number in pattern.findall(text):
                found.setdefault(f"Q{number}", []).append(f"PR #{pull['number']}")
    for branch in branches:
        if branch in merged:
            continue
        for number in pattern.findall(branch.rsplit("/", 1)[-1]):
            found.setdefault(f"Q{number}", []).append(f"branch {branch}")
    return {key: sorted(set(value)) for key, value in found.items()}


def available(queue: list[dict], claimed: dict[str, list[str]]) -> list[dict]:
    """Unclaimed Ready or In-progress items whose dependencies are Done, in priority order.

    An In-progress row without an open PR or unmerged branch is partial work that any agent
    may resume; it is marked ``resume``.
    """
    states = {row["id"]: row["state"].lower() for row in queue}
    found = []
    for row in queue:
        state = row["state"].lower()
        if not state.startswith((READY, IN_PROGRESS)) or row["id"] in claimed:
            continue
        if all(states.get(dep, "").startswith(DONE) for dep in row["depends"]):
            found.append(dict(row, resume=state.startswith(IN_PROGRESS)))
    return found


def next_task(queue: list[dict], claimed: dict[str, list[str]]) -> dict | None:
    """First available item (Ready, or In progress without an active claim)."""
    found = available(queue, claimed)
    return found[0] if found else None


def _run(*command: str, cwd: Path = ROOT) -> str | None:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def local_state(fetch: bool) -> dict:
    fetched = _run("git", "fetch", "--quiet", "origin") is not None if fetch else None
    counts = _run("git", "rev-list", "--left-right", "--count", "HEAD...origin/main")
    ahead, behind = (int(x) for x in counts.split()) if counts else (None, None)
    status = _run("git", "status", "--porcelain")
    worktrees = _run("git", "worktree", "list", "--porcelain") or ""
    remote = _run("git", "branch", "-r", "--format=%(refname:short)") or ""
    merged = _run("git", "branch", "-r", "--merged", "origin/main", "--format=%(refname:short)")
    return {
        "fetched": fetched,
        "branch": _run("git", "rev-parse", "--abbrev-ref", "HEAD"),
        "head": _run("git", "rev-parse", "HEAD"),
        "origin_main": _run("git", "rev-parse", "origin/main"),
        "ahead_of_main": ahead,
        "behind_main": behind,
        "uncommitted": None if status is None else [x for x in status.splitlines() if x],
        "worktrees": [
            line.split(" ", 1)[1] for line in worktrees.splitlines() if line.startswith("worktree ")
        ],
        "stashes": len((_run("git", "stash", "list") or "").splitlines()),
        "remote_branches": [b for b in remote.splitlines() if b and b != "origin"],
        "merged_branches": [b for b in (merged or "").splitlines() if b],
        "main_queue": _run("git", "show", "origin/main:NEXT_WORK.md"),
    }


def _github(path: str) -> object | None:
    if shutil.which("gh"):
        output = _run("gh", "api", path)
        if output is not None:
            return json.loads(output)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urlopen(Request("https://api.github.com/" + path, headers=headers), timeout=20) as r:
            return json.load(r)
    except (OSError, URLError, ValueError):
        return None


def _checks(sha: str) -> str:
    data = _github(f"repos/{REPOSITORY}/commits/{sha}/check-runs?per_page=100")
    if not isinstance(data, dict):
        return "unknown"
    runs = data.get("check_runs", [])
    if not runs:
        return "none"
    if any(run["status"] != "completed" for run in runs):
        return "pending"
    bad = [run["name"] for run in runs if run["conclusion"] not in ("success", "skipped")]
    return "failure: " + ", ".join(bad) if bad else f"success ({len(runs)})"


def github_state(main_sha: str | None) -> dict | None:
    pulls = _github(f"repos/{REPOSITORY}/pulls?state=open&per_page=100")
    if not isinstance(pulls, list):
        return None
    home = _github(f"repos/{REPOSITORY}/issues/189")
    return {
        "main_checks": _checks(main_sha) if main_sha else "unknown",
        "pulls": [
            {
                "number": pull["number"],
                "title": pull["title"],
                "branch": pull["head"]["ref"],
                "author": pull["user"]["login"],
                "draft": pull["draft"],
                "updated": pull["updated_at"],
                "checks": _checks(pull["head"]["sha"]),
            }
            for pull in pulls
        ],
        "project_home_updated": home.get("updated_at") if isinstance(home, dict) else None,
    }


def _pinned_files(folder: Path, delivery: dict) -> dict[str, str]:
    """Return ok, mismatch or missing for every pinned file of a delivery."""
    files = {}
    for name, pin in delivery["files"].items():
        path = folder / name
        if not path.is_file():
            files[name] = "missing"
            continue
        with path.open("rb") as handle:
            digest = file_digest(handle, "sha256").hexdigest()
        ok = digest == pin["sha256"] and path.stat().st_size == pin["bytes"]
        files[name] = "ok" if ok else "mismatch"
    return files


def bundle_state(folder: Path, delivery: dict, restore_into: Path | None) -> dict:
    """Verify a split backup bundle and optionally extract its archive into a new directory.

    The archive is stored on Drive as ordered parts. Their concatenation must match the
    pinned archive size and SHA-256, and the tar must hold the expected number of members.
    """
    files = _pinned_files(folder, delivery)
    result = {"version": delivery["version"], "files": files, "ok": False}
    if not all(state == "ok" for state in files.values()):
        return result
    archive = delivery["archive"]
    digest, size = sha256(), 0
    for part in archive["parts"]:
        with (folder / part).open("rb") as handle:
            while chunk := handle.read(1 << 20):
                digest.update(chunk)
                size += len(chunk)
    joined_ok = digest.hexdigest() == archive["sha256"] and size == archive["bytes"]
    receipt = {"status": "verified", "archive": archive["name"], "joined_sha256_ok": joined_ok}
    result["receipt"] = receipt
    if not joined_ok:
        result["error"] = "joined parts do not match the pinned archive"
        return result
    try:
        with tempfile.TemporaryDirectory() as scratch:
            joined = Path(scratch) / archive["name"]
            with joined.open("wb") as out:
                for part in archive["parts"]:
                    with (folder / part).open("rb") as handle:
                        shutil.copyfileobj(handle, out)
            with tarfile.open(joined, "r:gz") as tar:
                members = tar.getmembers()
                if restore_into is not None:
                    if os.path.lexists(restore_into) or not restore_into.parent.is_dir():
                        raise FileExistsError(f"restore target must be new: {restore_into}")
                    restore_into.mkdir()
                    tar.extractall(restore_into, filter="data")
                    receipt["status"] = "restored"
    except (OSError, tarfile.TarError) as error:
        result["error"] = str(error) or type(error).__name__
        return result
    receipt["members"] = len(members)
    receipt["matches_pins"] = len(members) == archive["expected_members"]
    result["ok"] = receipt["matches_pins"]
    return result


def drive_state(
    folder: Path,
    restore_into: Path | None,
    pins_path: Path = PINS,
    version: str | None = None,
) -> list[dict]:
    """Check pinned deliveries in folder and verify (or restore) them with drive_handoff.

    Every result carries ``ok``. A restore needs exactly one selected delivery.
    """
    deliveries = json.loads(pins_path.read_text("utf-8"))["deliveries"]
    if version is not None:
        deliveries = [d for d in deliveries if d["version"] == version]
        if not deliveries:
            raise ValueError(f"unknown delivery version: {version}")
    if restore_into is not None and len(deliveries) != 1:
        raise ValueError("--restore-into needs one delivery: pass --delivery VERSION")
    if version is None:
        # A downloaded folder normally holds one delivery: skip pins with no file present.
        present = [d for d in deliveries if any((folder / name).is_file() for name in d["files"])]
        deliveries = present or deliveries
    results = []
    for delivery in deliveries:
        if delivery.get("kind") == BUNDLE:
            results.append(bundle_state(folder, delivery, restore_into))
            continue
        files = _pinned_files(folder, delivery)
        result = {"version": delivery["version"], "files": files, "ok": False}
        if all(state == "ok" for state in files.values()):
            from scripts.drive_handoff import verify

            try:
                receipt = verify(
                    folder / delivery["catalog"],
                    folder / delivery["archive"],
                    delivery["files"][delivery["catalog"]]["sha256"],
                    restore_into,
                )
            except Exception as error:  # report every verification failure as a result
                result["error"] = str(error) or type(error).__name__
            else:
                receipt["matches_pins"] = (
                    receipt["artifacts_verified"] == delivery["expected_artifacts"]
                    and receipt["database_sha256"] == delivery["expected_database_sha256"]
                )
                result["receipt"] = receipt
                result["ok"] = receipt["matches_pins"]
        results.append(result)
    return results


def uv_command() -> list[str]:
    """How to start uv here: the program itself, or the Python module on Windows installs."""
    if found := shutil.which("uv"):
        return [found]
    for name in ("python", "py", "python3"):
        if (python := shutil.which(name)) and _run(python, "-m", "uv", "--version") is not None:
            return [python, "-m", "uv"]
    raise ValueError("uv is not installed; see docs/00-project/stage-02/ENVIRONMENT.md")


def run_checks() -> list[dict]:
    uv = uv_command()
    return [
        {
            "command": " ".join(command),
            "passed": subprocess.run(
                [*uv, "run", "--locked", "--no-sync", *command], cwd=ROOT
            ).returncode
            == 0,
        }
        for command in CHECKS
    ]


def blockers(local: dict, github: dict | None) -> list[str]:
    """Conditions under which no next task may be selected (fail closed)."""
    notes = []
    if local["fetched"] is not True:
        notes.append("origin was not fetched: synchronize before choosing work")
    if local["head"] is None or local["origin_main"] is None or local["behind_main"] is None:
        notes.append("git HEAD or origin/main is unknown")
    if local["uncommitted"] is None:
        notes.append("git status failed: local changes are unknown")
    elif local["uncommitted"]:
        notes.append(f"{len(local['uncommitted'])} uncommitted paths: preserve them first")
    if local["behind_main"]:
        notes.append(f"checkout is {local['behind_main']} commits behind origin/main")
    if local["branch"] == "main" and local["ahead_of_main"]:
        notes.append("local main has commits not on origin/main: move them to a branch")
    if local["main_queue"] is None:
        notes.append("NEXT_WORK.md on origin/main is unreadable")
    if github is None:
        notes.append("GitHub API unavailable: open PRs and claims are unknown")
    else:
        if not github["main_checks"].startswith("success"):
            notes.append(f"main CI is {github['main_checks']}")
        if github["project_home_updated"] is None:
            notes.append("Project Home #189 is unreadable: newer owner decisions are unknown")
    return notes


def report(args: argparse.Namespace) -> dict:
    local = local_state(fetch=not args.offline)
    github = None if args.offline else github_state(local["origin_main"])
    queue = parse_queue(local["main_queue"] or "")
    claimed = claims(
        github["pulls"] if github else [], local["remote_branches"], local["merged_branches"]
    )
    stop = blockers(local, github)
    result = {
        "local": {
            k: v
            for k, v in local.items()
            if k not in ("remote_branches", "merged_branches", "main_queue")
        },
        "github": github,
        "queue_source": "origin/main:NEXT_WORK.md",
        "queue": [dict(row, claimed_by=claimed.get(row["id"], [])) for row in queue],
        "available": [] if stop else [row["id"] for row in available(queue, claimed)],
        "next_task": None if stop else next_task(queue, claimed),
        "blockers": stop,
    }
    if args.drive_dir:
        result["drive"] = drive_state(args.drive_dir, args.restore_into, version=args.delivery)
    if args.checks:
        result["checks"] = run_checks()
    return result


def failed(result: dict) -> bool:
    """True when a requested Drive verification, restore or check did not pass."""
    drive = result.get("drive")
    if drive is not None and not (drive and all(item["ok"] for item in drive)):
        return True
    return any(not check["passed"] for check in result.get("checks", []))


def render(result: dict) -> str:
    local, lines = result["local"], []
    dirty = "unknown" if local["uncommitted"] is None else len(local["uncommitted"])
    lines.append(f"Checkout: {local['branch']} @ {(local['head'] or '?')[:9]}")
    lines.append(
        f"origin/main: {(local['origin_main'] or '?')[:9]}  ahead={local['ahead_of_main']} "
        f"behind={local['behind_main']}  uncommitted={dirty}  "
        f"worktrees={len(local['worktrees'])}  stashes={local['stashes']}"
    )
    github = result["github"]
    if github:
        lines.append(f"main CI: {github['main_checks']}")
        lines.append(f"Open PRs ({len(github['pulls'])}):")
        for pull in github["pulls"]:
            draft = " draft" if pull["draft"] else ""
            lines.append(
                f"  #{pull['number']}{draft} [{pull['checks']}] {pull['author']}: {pull['title']}"
            )
    lines.append("Execution queue (origin/main):")
    for row in result["queue"]:
        claim = f"  <- {', '.join(row['claimed_by'])}" if row["claimed_by"] else ""
        lines.append(f"  {row['id']} [{row['state']}] {row['work']}{claim}")
    task = result["next_task"]
    if result["blockers"]:
        lines.append("Next task: BLOCKED until these are resolved:")
        lines.extend(f"  - {note}" for note in result["blockers"])
    elif task:
        resume = " (resume partial work)" if task.get("resume") else ""
        lines.append(f"Next task: {task['id']}{resume} — {task['work']}")
        lines.append(f"Available, in priority order: {', '.join(result['available'])}")
    else:
        lines.append("Next task: none ready")
    for delivery in result.get("drive", []):
        status = "OK" if delivery["ok"] else "FAILED"
        lines.append(f"Drive {delivery['version']}: {status} {delivery['files']}")
        if "error" in delivery:
            lines.append(f"  error: {delivery['error']}")
        if "receipt" in delivery:
            receipt = delivery["receipt"]
            if "artifacts_verified" in receipt:
                lines.append(
                    f"  {receipt['status']} artifacts={receipt['artifacts_verified']} "
                    f"db={receipt['database_sha256'][:12]} matches_pins={receipt['matches_pins']}"
                )
            else:
                lines.append(
                    f"  {receipt['status']} {receipt['archive']} "
                    f"joined_sha256_ok={receipt['joined_sha256_ok']} "
                    f"members={receipt.get('members', '?')} "
                    f"matches_pins={receipt.get('matches_pins', False)}"
                )
    for check in result.get("checks", []):
        lines.append(f"Check {'PASS' if check['passed'] else 'FAIL'}: {check['command']}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--offline", action="store_true", help="skip fetch and GitHub API")
    parser.add_argument("--drive-dir", type=Path, help="folder holding a downloaded delivery")
    parser.add_argument("--delivery", help="pinned delivery version to verify or restore")
    parser.add_argument("--restore-into", type=Path, help="fresh directory for a full restore")
    parser.add_argument("--checks", action="store_true", help="run lint, format and unit tests")
    args = parser.parse_args()
    if (args.restore_into or args.delivery) and not args.drive_dir:
        parser.error("--restore-into and --delivery require --drive-dir")
    if hasattr(sys.stdout, "reconfigure"):  # a Windows console or pipe may not be UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = report(args)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else render(result))
    sys.exit(1 if failed(result) else 0)


if __name__ == "__main__":
    main()
