"""Report whether this computer can run the product, and whether its stored data is whole.

  python -m scripts.product_check          readable report
  python -m scripts.product_check --json   the same facts for a program

It only reads. Exit code 1 means that something must be fixed before the product can be trusted.
"""

import argparse
import ctypes
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".local" / "product"
EXTRAS = {"websockets": "15.0.1", "python-multipart": "0.0.22"}


def memory():
    """(total, available) bytes, or None where the system does not say."""
    if os.name == "nt":

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong)
                for name in ("total", "free", "page", "page_free", "virtual", "virtual_free", "ext")
            ]

        status = Status(length=ctypes.sizeof(Status))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.total, status.free
        return None
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
    except OSError:
        return None
    values = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in lines}
    return values["MemTotal"], values["MemAvailable"]


def gpus():
    """NVIDIA cards with their memory. The engines of the product use only the processor."""
    if shutil.which("nvidia-smi") is None:
        return []
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def computer(root):
    from backend.product_engines import ENGINES, problems
    from backend.product_store import FREE_BYTES

    found, issues = memory(), []
    extras = {}
    for name, wanted in EXTRAS.items():
        try:
            extras[name] = version(name)
        except PackageNotFoundError:
            extras[name] = None
        if extras[name] != wanted:
            issues.append(f"{name} {wanted} is not installed; run scripts/start_product.ps1")
    engines = {ident: list(problems(ident)) for ident in ENGINES}
    issues += [f"{ident} cannot run: {', '.join(why)}" for ident, why in engines.items() if why]
    free = shutil.disk_usage(root if root.exists() else root.anchor).free
    if free < FREE_BYTES:
        issues.append("Less than 2 GB of disk space is free, so builds are refused")
    if sys.version_info[:2] != (3, 12):
        issues.append("The locked environment needs Python 3.12")
    facts = dict(
        python=platform.python_version(),
        system=platform.platform(),
        processors=os.cpu_count(),
        memoryBytes=found and found[0],
        freeMemoryBytes=found and found[1],
        freeDiskBytes=free,
        nvidiaGpus=gpus(),
        packages=extras,
        engines=engines,
    )
    return facts, issues


def size(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def storage(root):
    """Compare the database with the files. Nothing is repaired or deleted here."""
    database = root / "product.sqlite"
    if not database.is_file():
        return dict(present=False), []
    issues = []
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
        state = db.execute("PRAGMA integrity_check").fetchone()[0]
        if state != "ok":
            return dict(present=True, database=state), ["The database is damaged: " + state]
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        owners = [json.loads(row[0]) for row in db.execute("SELECT data FROM owners")]
        assets = {row[0] for row in db.execute("SELECT id FROM assets")}
        damaged = sum(
            sha256(jpeg).hexdigest() != digest
            for digest, jpeg in db.execute("SELECT digest,jpeg FROM product_frames")
        )
        changed = []
        if "product_log" in tables:
            from backend.product_log import broken, entries

            captures = [row[0] for row in db.execute("SELECT DISTINCT sid FROM product_log")]
            changed = [sid for sid in captures if broken(sid, entries(db, sid))]
        waiting = db.execute("SELECT COUNT(*) FROM product_cleanup").fetchone()[0]
        queue = (
            db.execute("SELECT COUNT(*) FROM product_queue").fetchone()[0]
            if "product_queue" in tables
            else 0
        )
    models = {m["id"]: m for s in owners for m in s["models"]}
    if damaged:
        issues.append(f"{damaged} stored photos differ from their checksum")
    if changed:
        issues.append(f"The logs of {len(changed)} captures were changed after they were written")
    if set(models) != assets:
        issues.append("The model list and the model files table differ")
    names = {mid + ext for mid in models for ext in (".glb", ".usdz")}
    names |= {
        f"{mid}-m.{ext}"
        for mid, m in models.items()
        if m.get("assets", {}).get("scale") == "metric"
        for ext in ("glb", "usdz")
    }
    # Optional: models work without these.
    extra = (".glb.gz", "-m.glb", "-m.usdz", "-m.glb.gz")
    packed = {mid + end for mid in models for end in extra}
    present = {p.name for p in (root / "assets").glob("*")}
    issues += [f"Model file {name} is missing" for name in sorted(names - present)]
    for mid, model in models.items():
        path = root / "assets" / (mid + ".glb")
        if model.get("glbSha256") and path.is_file():
            if sha256(path.read_bytes()).hexdigest() != model["glbSha256"]:
                issues.append(f"Model file {path.name} was changed after its check")
    known = {x["id"] for s in owners for key in ("jobs", "sessions") for x in s[key]}
    runs = [p for p in (root / "runs").glob("*") if p.is_dir()]
    facts = dict(
        present=True,
        database="ok",
        restaurants=len(owners),
        models=len(models),
        queuedBuilds=queue,
        waitingForCleanup=waiting,
        databaseBytes=database.stat().st_size,
        modelBytes=size(root / "assets"),
        buildFolderBytes=size(root / "runs"),
        filesWithoutRecord=sorted(present - names - packed),
        buildFoldersWithoutRecord=sorted(p.name for p in runs if p.name not in known),
    )
    return facts, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    machine, first = computer(ROOT)
    data, second = storage(ROOT)
    issues = first + second
    if args.json:
        print(json.dumps(dict(computer=machine, storage=data, issues=issues), indent=1))
    else:
        for title, facts in (("Computer", machine), ("Storage", data)):
            print(title)
            for key, value in facts.items():
                if key.endswith("Bytes") and value is not None:
                    value = f"{value / 1024**3:.2f} GB"
                print(f"  {key}: {value}")
        print("\n".join(["To fix:", *("  " + x for x in issues)] if issues else ["All good"]))
    raise SystemExit(int(bool(issues)))


if __name__ == "__main__":
    main()
