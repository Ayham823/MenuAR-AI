"""Everyday actions for one computer: status, doctor and sync.

``start.ps1 -Status``, ``-Doctor`` and ``-Sync`` call this module. It joins the existing tools and
adds no store of its own. Status and doctor change nothing. Sync never overwrites local work,
never deletes, never merges branches and never touches a live database.
"""

import argparse
import json
import os
import shutil
import socket
import sys
from pathlib import Path

from backend import diagnose
from scripts import data_versions, registry, resume, sync_data

STATE = resume.ROOT / ".local" / "menuar-workspace"
ABSENT = "not on this computer"
MOVE_AWAY = "Your copy was kept. Move it away and run sync to get a fresh one"
DAMAGED = "If the store is damaged, see 'Damaged store' in scripts/data_versions.py.md"
PORTS = {"Windows workspace": 8767, "Docker workspace": 8765}


def listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def line(state: str, name: str, detail: str, action: str = "") -> dict:
    """One result. ``state`` is ok, note or problem; only a problem makes the command fail."""
    return {"state": state, "name": name, "detail": detail, "action": action}


def code_state(offline: bool) -> dict:
    local = resume.local_state(fetch=not offline)
    if None in (local["head"], local["behind_main"], local["uncommitted"]):
        return line("problem", "Code", "Git could not read this checkout", "Run git status")
    if not offline and local["fetched"] is not True:
        return line("note", "Code", "GitHub could not be reached", "Check the connection")
    changed, behind = len(local["uncommitted"] or []), local["behind_main"]
    detail = f"{local['branch']} at {(local['head'] or '?')[:9]}, {behind} behind main, {changed} uncommitted"
    return line("ok" if not changed and not behind else "note", "Code", detail)


def data_state(store: data_versions.Store) -> list[dict]:
    rows = []
    status = store.status()
    actions = {
        "changed since newest version": "publish {0}",
        "no version yet": "publish {0}",
        "diverged: merge needed": "merge {0}",
        "older than newest version": "update {0}",
        "own work, not based on newest version": "update {0}",
        "files of newest version are missing": "update {0}",
    }
    for row in status["collections"]:
        if row["scope"] == data_versions.SHARED:
            name, action = row["collection"], actions.get(row["state"], "")
            if row["problem"]:
                detail = f"{row['state']}: {row['problem']}"
                action = "Nothing was changed. Correct this folder, then run status again"
                rows.append(line("problem", f"Data {name}", detail, action))
                continue
            action = action and "Run: python -m scripts.data_versions " + action.format(name)
            if row["state"] == ABSENT:
                action = "Run sync"
            elif row["state"] == "restored copy was changed":
                action = MOVE_AWAY
            rows.append(line("note" if action else "ok", f"Data {name}", row["state"], action))
            if row["not_in_store"] and status["store"]:
                count = len(row["not_in_store"])
                action = f"Run: python -m scripts.data_versions push {name}"
                rows.append(
                    line("note", f"Store {name}", f"{count} versions are not in the store", action)
                )
    rows += [
        line("note", f"Folder {name}", "no rights decision", "Add it to configs/data-versions.json")
        for name in status["undecided_folders"]
    ]
    rows += [line("note", "Data store", note) for note in status["warnings"]]
    return rows


def status(store: data_versions.Store, offline: bool = False) -> list[dict]:
    """What is here: code, running workspaces, deliveries and data versions."""
    rows = [code_state(offline)]
    for name, port in PORTS.items():
        up = listening(port)
        rows.append(line("ok", name, f"running on http://127.0.0.1:{port}" if up else "stopped"))
    local = sync_data.read_registry(store.data)["deliveries"]
    for item in sync_data.deliveries():
        name, folder = f"Delivery {item['version']}", store.data / "restored" / item["version"]
        there = folder.is_dir() and any(folder.iterdir())
        if there and item["version"] in local:
            rows.append(line("ok", name, "restored here"))
        elif there:
            rows.append(line("note", name, "files are here but were never verified", "Run sync"))
        elif item["version"] in local:
            rows.append(line("problem", name, "registered, but its files are gone", "Run sync"))
        else:
            action = f"Download {item['drive_folder']}, then run sync"
            rows.append(line("note", name, ABSENT, action))
    return rows + data_state(store)


def doctor(store: data_versions.Store, state: Path = STATE, deep: bool = False) -> list[dict]:
    """Whether this computer can run the project, with a cause and next step for each problem."""
    rows = []
    for tool, need in (("git", True), ("node", False), ("docker", False)):
        found = shutil.which(tool)
        rows.append(
            line(
                "ok" if found else "problem" if need else "note",
                tool,
                "found" if found else "not found",
                ""
                if found
                else "Install it"
                if need
                else "Only needed for Docker or browser tests",
            )
        )
    try:
        resume.uv_command()
        rows.append(line("ok", "uv", "found"))
    except ValueError:
        rows.append(line("note", "uv", "not found", "Needed for setup and data versions"))
    health = diagnose.report(state, deep)
    for row in [*health["services"], *health["packages"]]:
        bad = row["status"] == "failed"
        good = row["status"] in ("ok", "off")
        problem = row.get("problem", {})
        rows.append(
            line(
                "problem" if bad else "ok" if good else "note",
                row["name"],
                row["detail"],
                problem.get("action", ""),
            )
        )
    lost = [row for row in registry.verify() if not row["ok"]]
    rows.append(
        line(
            "note" if lost else "ok",
            "Old versions",
            f"{len(lost)} recorded commits are not on this computer"
            if lost
            else "every recorded commit is on this computer",
            "Run: python -m scripts.registry verify --fetch" if lost else "",
        )
    )
    return rows + data_state(store)


def sync(store: data_versions.Store, offline: bool = False) -> list[dict]:
    """Bring this computer up to date without replacing anything that is already here."""
    rows = []
    code = code_state(offline)
    local = resume.local_state(fetch=False)
    clean = local["uncommitted"] == []
    if local["branch"] == "main" and local["behind_main"] and clean and not local["ahead_of_main"]:
        if registry.git("merge", "--ff-only", "--quiet", "origin/main") is None:
            code = line("problem", "Code", "main could not be moved forward", "Run git status")
        else:
            code = line("ok", "Code", f"main moved forward by {local['behind_main']} commits")
    elif local["behind_main"]:
        code["action"] = "Your branch or edits were left alone. Update it when you are ready"
    rows.append(code)

    remote = store.remote()
    downloads = sync_data.default_sources()
    registered = sync_data.read_registry(store.data)["deliveries"]
    for item in sync_data.deliveries():
        name = f"Delivery {item['version']}"
        folder = store.data / "restored" / item["version"]
        if folder.is_dir() and item["version"] in registered:
            check = sync_data.readback(item, store.data)
            detail = "verified" if check["ok"] else check["error"]
            action = "" if check["ok"] else "Files were kept. See sync_data --verify-local"
            rows.append(line("ok" if check["ok"] else "problem", name, detail, action))
            continue
        # The store sits in the shared Drive folder, next to the folder of each delivery.
        shared = item["drive_folder"].removeprefix("My Drive/MenuAR-AI/")
        folder = remote.parent / shared if remote else None
        places = [*downloads, folder] if folder and folder.is_dir() else downloads
        try:
            result = sync_data.sync(item, places, store.data)
        except (OSError, ValueError) as error:
            rows.append(line("problem", name, f"stopped: {str(error)[:200]}", "Run sync again"))
            continue
        if result["ok"]:
            rows.append(line("ok", name, "restored and verified"))
        else:
            # Every file is there but some bytes are wrong: damage, not an unfinished download.
            damaged = "missing" not in result.get("files", {}).values()
            action = f"Download {item['drive_folder']} and run again"
            rows.append(line("problem" if damaged else "note", name, result["error"], action))

    book = data_versions.load(store.records)
    for name, item in book["collections"].items():
        tips = data_versions.heads(book, name)
        if item["scope"] != data_versions.SHARED or len(tips) != 1:
            continue
        try:
            if store.source(book, name).is_dir() and store.position(book, name) == "current":
                rows.append(line("ok", f"Data {name}", "newest version is here"))
                continue
            if not store.in_store(tips[0]) and not store.in_cache(tips[0]):
                detail = "newest version is not in the store of this computer"
                action = "Connect the store, or push from the computer that made the version"
                rows.append(line("note", f"Data {name}", detail, action))
                continue
            result = store.restore(name)
        except data_versions.Edited as error:
            rows.append(line("note", f"Data {name}", str(error), MOVE_AWAY))
        except (OSError, ValueError) as error:
            # The version should be there, so a failure means damage and never a mere note.
            detail = f"could not be restored: {str(error)[:200]}"
            rows.append(line("problem", f"Data {name}", detail, DAMAGED))
        else:
            rows.append(line("ok", f"Data {name}", f"{result['status']} in {result['into']}"))
    # Say what still needs attention. Sync has already reported what is absent.
    return rows + [
        row for row in data_state(store) if row["state"] != "ok" and row["detail"] != ABSENT
    ]


def show(rows: list[dict]) -> None:
    for row in rows:
        mark = {"ok": "OK  ", "note": "NOTE", "problem": "FAIL"}[row["state"]]
        print(f"{mark}  {row['name']}: {row['detail']}")
        if row["action"]:
            print(f"      {row['action']}")
    problems = sum(row["state"] == "problem" for row in rows)
    notes = sum(row["state"] == "note" for row in rows)
    print(f"\n{problems} problems, {notes} notes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("status", "doctor", "sync"))
    parser.add_argument("--offline", action="store_true", help="do not contact GitHub")
    parser.add_argument("--deep", action="store_true", help="doctor: also import every engine")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()
    store = data_versions.Store()
    if args.action == "doctor":
        rows = doctor(store, Path(os.environ.get("MENUAR_DATA_DIR") or STATE), args.deep)
    else:
        rows = {"status": status, "sync": sync}[args.action](store, args.offline)
    print(json.dumps(rows, indent=2, ensure_ascii=False)) if args.json else show(rows)
    return int(any(row["state"] == "problem" for row in rows))


if __name__ == "__main__":
    sys.exit(main())
