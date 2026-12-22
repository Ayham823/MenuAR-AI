"""Immutable local comparisons using the same prepared frames for each revision."""

import base64
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from uuid import uuid4

from backend.level_generation import GenerationBusy, prepare
from scripts.phone_ar import load_models, package
from scripts.sync_data import DATA

ROOT = Path(__file__).resolve().parents[1]
BASE = "704bace4e6cfa11a778099503dbf5cfa6ece1a7a"
V2 = "8f9c09e13a4e9e2c82e752a80ce763c948cc5626"
VERSIONS = {"colmap-sparse-v1": BASE, "colmap-surface-v1": BASE, "colmap-surface-v2": V2}
BURGER = DATA / "restored/2026-12-16.1/real-food-pilot/2026-12-16-burgers/tray"
RUNS = DATA / "playground"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sources(level):
    if level == "colmap-sparse-v1":
        return ["scripts/engines.py"]
    common = ["ai/ar_model.py", "ai/surface.py", "ai/textured_ar.py", "scripts/surface.py"]
    return common + ["ai/surface_realism.py"] if level == "colmap-surface-v2" else common


def checkout(level, location):
    """Materialize the selected source paths at the recorded object IDs."""
    hashes = {}
    for name in sources(level):
        data = subprocess.check_output(
            ["git", "show", VERSIONS[level] + ":" + name], cwd=ROOT, stderr=subprocess.PIPE
        )
        path = location / name
        path.parent.mkdir(exist_ok=True, parents=True)
        (path.parent / "__init__.py").touch()
        path.write_bytes(data)
        hashes[name] = sha256(data).hexdigest()
    return hashes


def burger():
    paths = sorted(BURGER.glob("tray_*.jpeg"))
    if len(paths) != 6:
        raise ValueError("Restore the approved six tray photos from delivery 2026-12-16.1.")
    return [base64.b64encode(path.read_bytes()).decode("ascii") for path in paths]


def save(folder, record):
    temporary = folder / ".trial.tmp"
    temporary.write_text(json.dumps(record, indent=2, allow_nan=False), encoding="utf8")
    temporary.replace(folder / "trial.json")


def run_engine(folder, level, trial, photos):
    start = monotonic()
    directory = folder / level
    directory.mkdir()
    trial["status"] = "failed"
    try:
        trial["sources"] = checkout(level, directory)
        inputs = folder / "input"
        if any(digest(inputs / item["name"]) != item["input_sha256"] for item in photos):
            raise ValueError("input_changed")
        ident = "trial-" + folder.name + "-" + level
        sparse = level == "colmap-sparse-v1"
        output = directory / "output"
        args = (
            [
                "scripts.engines",
                "sfm",
                str(inputs),
                str(output),
                "--camera-mode",
                "SINGLE",
                "--cpu-profile",
            ]
            if sparse
            else [
                "scripts.surface",
                "build",
                str(inputs),
                str(output),
                "--id",
                ident,
                "--level",
                level,
                "--title",
                level,
            ]
        )
        trial["command"] = [arg.replace(str(folder), "{trial}") for arg in args]
        with (directory / "log.txt").open("xb") as log:
            result = subprocess.run(
                [sys.executable, "-m", *args],
                cwd=directory,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=1200,
                env={
                    **os.environ,
                    "PYTHONPATH": "",
                    "OMP_NUM_THREADS": "2",
                    "OPENBLAS_NUM_THREADS": "2",
                },
            )
        if result.returncode not in (0, 2) or not (output / "summary.json").exists():
            trial["reason"] = "engine_error"
            return
        summary = json.loads((output / "summary.json").read_bytes())
        trial["options"] = summary.get("options", {})
        if sparse:
            if not summary["models"]:
                trial["reason"] = "no_registered_model"
                return
            best = max(summary["models"], key=lambda item: (item["registered"], item["points"]))
            trial["metrics"] = best
            if best["registered"] < 3 or best["points"] < 4:
                trial["reason"] = "insufficient_geometry"
                return
            package(
                output / best["ply"],
                directory / "model",
                ident=ident,
                title=level,
                data_class="preview",
                representation="sparse_points",
                source="Local matched comparison",
                note="Display scale only.",
                level=level,
            )
        else:
            trial["metrics"] = {
                key: summary.get(key)
                for key in ("registered", "faces", "mean_reprojection_px", "sparse_points")
            }
            if "package" not in summary:
                trial["reason"] = summary.get("reason", "no_surface")
                return
            trial["metrics"]["triangles"] = summary["package"]["mesh"]["triangles"]
        entry = load_models(directory / "model" if sparse else output)[0]
        trial.update(status="succeeded", model=entry.ident, files=entry.manifest["files"])
    except subprocess.CalledProcessError:
        trial["reason"] = "revision_unavailable"
    except subprocess.TimeoutExpired:
        trial["reason"] = "timeout"
    except Exception as error:
        trial["reason"] = type(error).__name__
    finally:
        trial["seconds"] = round(monotonic() - start, 3)


class Playground:
    def __init__(self, store):
        self.store = store
        self.current = None
        RUNS.mkdir(parents=True, exist_ok=True)

    def submit(self, photos=None, levels=None):
        levels = list(VERSIONS) if levels is None else levels
        if (
            not isinstance(levels, list)
            or not levels
            or any(not isinstance(x, str) or x not in VERSIONS for x in levels)
            or len(levels) != len(set(levels))
        ):
            raise ValueError("Choose at least one installed engine.")
        if not self.store.lock.acquire(blocking=False):
            raise GenerationBusy
        try:
            ident = uuid4().hex
            folder = RUNS / ident
            with TemporaryDirectory(dir=RUNS) as temp:
                staging = Path(temp)
                recorded = prepare(burger() if photos is None else photos, staging)
                record = dict(
                    id=ident,
                    created=datetime.now(UTC).isoformat(),
                    dish="Burger" if photos is None else "Upload",
                    photos=recorded,
                    environment={
                        name: version(name)
                        for name in (
                            "pillow",
                            "pycolmap",
                            "numpy",
                            "scipy",
                            "opencv-python-headless",
                            "scikit-image",
                        )
                    },
                    trials={
                        level: dict(commit=VERSIONS[level], status="queued") for level in levels
                    },
                )
                save(staging, record)
                staging.rename(folder)
            self.current = ident
            Thread(target=self.run, args=(folder, record), daemon=False).start()
            return ident
        except Exception:
            self.current = None
            self.store.lock.release()
            raise

    def run(self, folder, record):
        try:
            for level, trial in record["trials"].items():
                trial["status"] = "processing"
                save(folder, record)
                run_engine(folder, level, trial, record["photos"])
                save(folder, record)
            from scripts.playground_backup import BACKUPS, transfer

            transfer(folder, BACKUPS)
        finally:
            self.current = None
            self.store.lock.release()

    def history(self):
        for path in sorted(
            RUNS.glob("*/trial.json"), key=lambda p: p.stat().st_mtime, reverse=True
        ):
            try:
                record = json.loads(path.read_bytes())
                if record["id"] != path.parent.name or not isinstance(record["trials"], dict):
                    continue
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if record["id"] != self.current:
                for trial in record["trials"].values():
                    if trial["status"] in {"queued", "processing"}:
                        trial["status"] = "interrupted"
            yield record

    def entries(self):
        for record in self.history():
            for level, trial in record["trials"].items():
                if level in VERSIONS and trial["status"] == "succeeded":
                    directory = RUNS / record["id"] / level
                    try:
                        loaded = load_models(
                            directory / ("model" if level == "colmap-sparse-v1" else "output")
                        )
                    except (ValueError, OSError, KeyError, TypeError, AttributeError):
                        continue
                    for entry in loaded:
                        if entry.ident == trial.get("model") and entry.manifest[
                            "files"
                        ] == trial.get("files"):
                            yield entry
