"""Bring a pinned Drive delivery onto this computer in one step, verified, in a fixed place.

Download the delivery's Drive folder (Drive gives a zip) or its files, then run
``python -m scripts.sync_data``. The command finds the download (``--from``, else the usual
Downloads folders, else the local inbox), checks every file against the SHA-256 pins in
``configs/drive-deliveries.json``, keeps a verified copy under ``.local/menuar-data/inbox``,
restores it once into ``.local/menuar-data/restored/<version>`` and records the result in
``.local/menuar-data/registry.json`` (set ``MENUAR_DATA`` to use another data folder). ``scripts.launch_workspace`` reads that registry, so the
restored 3D packages appear in the viewer without flags. Nothing existing is overwritten or
deleted: a version already restored is only re-checked.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path

from scripts.resume import PINS, ROOT, _pinned_files, drive_state

DATA = Path(os.environ.get("MENUAR_DATA") or ROOT / ".local" / "menuar-data").resolve()
REGISTRY = "registry.json"
FORMAT = "menuar.local-data.v1"


def deliveries(pins: Path = PINS) -> list[dict]:
    return json.loads(pins.read_text("utf-8"))["deliveries"]


def default_sources() -> list[Path]:
    """Where a manual Drive download usually lands (Linux, WSL and Windows paths)."""
    places = [Path.home() / "Downloads"]
    windows = Path("/mnt/c/Users")
    if windows.is_dir():
        places.extend(sorted(windows.glob("*/Downloads")))
    profile = os.environ.get("USERPROFILE")
    if profile:
        places.append(Path(profile) / "Downloads")
    return [place for place in dict.fromkeys(places) if place.is_dir()]


def _candidates(source: Path, delivery: dict) -> list[Path]:
    """Folders and zips under source that may hold the delivery, best first."""
    if source.is_file():
        return [source] if zipfile.is_zipfile(source) else []
    if not source.is_dir():
        return []
    found = [source]
    stem = Path(delivery.get("drive_folder", "")).name
    if stem:
        found += [path for path in sorted(source.glob(f"{stem}*")) if path.is_dir()]
        found += sorted(
            (p for p in source.glob(f"{stem}*.zip") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    return found


def stage(candidate: Path, delivery: dict, into: Path) -> int:
    """Copy the delivery's pinned files from a folder or Drive zip into ``into``.

    Files are matched by name only; zip members larger than their pin are refused, so a
    zip can never write outside ``into`` or fill the disk. Returns how many files were found.
    """
    pins = delivery["files"]
    count = 0
    if candidate.is_dir():
        for name in pins:
            path = candidate / name
            if path.is_file() and not (into / name).exists():
                shutil.copyfile(path, into / name)
                count += 1
        return count
    try:
        with zipfile.ZipFile(candidate) as archive:
            for info in archive.infolist():
                name = Path(info.filename).name
                if info.is_dir() or name not in pins or (into / name).exists():
                    continue
                if info.file_size != pins[name]["bytes"]:
                    continue
                with archive.open(info) as stream, (into / name).open("xb") as out:
                    shutil.copyfileobj(stream, out)
                count += 1
    except (zipfile.BadZipFile, zlib.error, EOFError):
        pass  # An unfinished download. The pins reject whatever came out of it.
    return count


def model_dirs(restored: Path) -> list[str]:
    """Folders in a restore that hold verified 3D packages, relative to the restore."""
    from frontend import models

    found = []
    for folder in sorted({path.parent for path in restored.rglob("*.json")}):
        try:
            if models.load(folder):
                found.append(folder.relative_to(restored).as_posix())
        except (OSError, ValueError, KeyError):
            continue
    return found


def read_registry(data: Path = DATA) -> dict:
    path = data / REGISTRY
    if not path.is_file():
        return {"format": FORMAT, "deliveries": {}}
    return json.loads(path.read_text("utf-8"))


def write_registry(data: Path, registry: dict) -> None:
    data.mkdir(parents=True, exist_ok=True)
    scratch = data / f".{REGISTRY}.tmp"
    scratch.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", "utf-8")
    scratch.replace(data / REGISTRY)


def active_model_dirs(data: Path | None = None) -> list[Path]:
    """Model folders of every restored delivery, newest version first (for launch_workspace)."""
    data = data or DATA
    try:
        records = read_registry(data)["deliveries"]
    except (OSError, ValueError, KeyError):
        return []
    folders = []
    for version in sorted(records, reverse=True):
        record = records[version]
        base = data / record.get("restored", "")
        folders += [base / rel for rel in record.get("models", []) if (base / rel).is_dir()]
    return folders


def inventory(root: Path) -> dict[str, str]:
    """Hash regular files only, refusing redirections and unreadable subtrees."""
    files = {}

    def visit(folder: Path) -> None:
        if folder.is_symlink() or folder.is_junction():
            raise ValueError("linked directory in restore")
        for path in folder.iterdir():
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"linked entry: {path.relative_to(root).as_posix()}")
            if path.is_dir():
                visit(path)
            elif path.is_file():
                with path.open("rb") as stream:
                    files[path.relative_to(root).as_posix()] = hashlib.file_digest(
                        stream, "sha256"
                    ).hexdigest()
            else:
                raise ValueError("unsupported entry in restore")

    visit(root)
    return files


def readback(delivery: dict, data: Path = DATA, pins: Path = PINS) -> dict:
    """Compare local files with a fresh, isolated restore from the pinned inbox."""
    version = delivery["version"]
    inbox = data / "inbox" / version
    restored = data / "restored" / version
    result = {"version": version, "ok": False}
    try:
        if not restored.is_dir():
            return {**result, "error": "restore missing"}
        if restored.parent.is_symlink() or restored.parent.is_junction():
            return {**result, "error": "linked restore parent"}
        with tempfile.TemporaryDirectory(prefix="menuar-readback-") as tmp:
            reference = Path(tmp) / "reference"
            (check,) = drive_state(inbox, reference, pins, version)
            if not check["ok"]:
                return {**result, "error": "inbox verification failed", "check": check}
            expected = inventory(reference)
        actual = inventory(restored)
        result.update(
            files=len(expected),
            sha256=hashlib.sha256(
                json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            missing=sorted(expected.keys() - actual.keys()),
            unexpected=sorted(actual.keys() - expected.keys()),
            changed=sorted(k for k in expected.keys() & actual.keys() if expected[k] != actual[k]),
        )
        if expected != actual:
            return {**result, "error": "restored files differ from pinned delivery"}
        return {**result, "ok": True, "check": check}
    except (OSError, ValueError) as exc:
        return {**result, "error": str(exc)}


def sync(
    delivery: dict,
    sources: list[Path],
    data: Path = DATA,
    pins: Path = PINS,
) -> dict:
    """Find, verify, keep and restore one delivery. Returns a result with ``ok``."""
    version = delivery["version"]
    inbox = data / "inbox" / version
    restored = data / "restored" / version
    result = {"version": version, "ok": False, "inbox": str(inbox), "restored": str(restored)}
    data.mkdir(parents=True, exist_ok=True)
    complete = inbox.is_dir() and all(
        state == "ok" for state in _pinned_files(inbox, delivery).values()
    )
    if not complete:
        with tempfile.TemporaryDirectory(dir=data, prefix=".staging-") as scratch:
            staging = Path(scratch)
            wrong = {}

            def take(candidate: Path) -> int:
                """Stage a source, but let a wrong file with a pinned name block no later source."""
                count = stage(candidate, delivery, staging)
                for name, state in _pinned_files(staging, delivery).items():
                    if state != "ok" and (staging / name).exists():
                        (staging / name).unlink()
                        wrong[name] = state
                return count

            if inbox.is_dir():
                take(inbox)
            for source in sources:
                for candidate in _candidates(source, delivery):
                    if take(candidate):
                        result.setdefault("found_in", []).append(str(candidate))
            files = _pinned_files(staging, delivery)
            files.update({name: wrong[name] for name in wrong if files[name] != "ok"})
            if not all(state == "ok" for state in files.values()):
                result["files"] = files
                result["error"] = "download incomplete or changed: some pinned files are missing"
                return result
            inbox.parent.mkdir(parents=True, exist_ok=True)
            if inbox.exists():
                # Keep the earlier partial inbox next to the verified one; delete nothing.
                inbox.rename(inbox.with_name(f"{version}.partial-{_stamp()}"))
            shutil.copytree(staging, inbox)
    if os.path.lexists(restored):
        result["status"] = "already restored"
    else:
        restored.parent.mkdir(parents=True, exist_ok=True)
        (check,) = drive_state(inbox, restored, pins, version)
        result["status"] = "restored"
        if not check["ok"]:
            return {**result, "check": check, "error": check.get("error", "verification failed")}
    check = readback(delivery, data, pins)
    result["readback"] = check
    if not check["ok"]:
        return {**result, "error": check["error"]}
    result["check"] = check.pop("check")
    models = model_dirs(restored) if restored.is_dir() else []
    registry = read_registry(data)
    registry["deliveries"][version] = {
        "restored": restored.relative_to(data).as_posix(),
        "inbox": inbox.relative_to(data).as_posix(),
        "models": models,
        "verified_at": _stamp(),
        "inventory_sha256": check["sha256"],
        "drive_folder": delivery.get("drive_folder"),
    }
    write_registry(data, registry)
    result.update(ok=True, models=models)
    return result


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def status(data: Path = DATA, pins: Path = PINS) -> list[dict]:
    records = read_registry(data)["deliveries"]
    return [
        {
            "version": d["version"],
            "drive_folder": d.get("drive_folder"),
            "local": records.get(d["version"]),
        }
        for d in deliveries(pins)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from",
        dest="sources",
        type=Path,
        action="append",
        help="downloaded Drive folder or zip (repeatable; default: Downloads folders)",
    )
    parser.add_argument("--delivery", help="pinned version (default: the newest pin)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--verify-local",
        action="store_true",
        help="audit all pins or --delivery without registering or repairing",
    )
    modes.add_argument("--status", action="store_true", help="show what is on this computer")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()
    if args.status:
        rows = status()
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        for row in [] if args.json else rows:
            local = row["local"]
            state = f"restored ({local['verified_at']})" if local else "not on this computer"
            print(f"{row['version']:<14} {state:<32} Drive: {row['drive_folder']}")
        return
    pinned = deliveries()
    if args.delivery:
        pinned = [d for d in pinned if d["version"] == args.delivery]
        if not pinned:
            parser.error(f"unknown delivery version: {args.delivery}")
    if args.verify_local:
        if args.sources:
            parser.error("--verify-local reads only the local inbox")
        rows = [readback(d) for d in pinned]
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                print(
                    row["version"], row.get("error") or f"OK {row['files']} files {row['sha256']}"
                )
                for key in ("missing", "changed", "unexpected"):
                    for name in row.get(key, []):
                        print(f"  {key}: {name}")
        sys.exit(0 if rows and all(row["ok"] for row in rows) else 1)
    delivery = pinned[-1]
    sources = args.sources or default_sources()
    result = sync(delivery, sources)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif result["ok"]:
        print(f"OK {result['version']}: {result['status']}, all SHA-256 pins match.")
        print(f"   files kept in {result['inbox']}")
        print(f"   restored into {result['restored']}")
        for folder in result["models"]:
            print(f"   3D packages: {folder}")
        print("Next: uv run --locked python -m scripts.launch_workspace")
    else:
        print(f"NOT OK {result['version']}: {result['error']}", file=sys.stderr)
        for name, state in result.get("files", {}).items():
            if state != "ok":
                print(f"   {state:<8} {name}", file=sys.stderr)
        if "readback" in result:
            print(
                "Preserve local edits. Audit with --verify-local before restoring separately.",
                file=sys.stderr,
            )
            sys.exit(1)
        searched = ", ".join(map(str, sources)) or "(no Downloads folder found)"
        print(
            f"Download Drive folder '{delivery.get('drive_folder')}' (zip or files), "
            f"then run again with --from <path>. Searched: {searched}",
            file=sys.stderr,
        )
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
