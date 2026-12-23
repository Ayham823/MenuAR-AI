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

from backend import measured_run
from backend.level_generation import GenerationBusy, prepare
from scripts.phone_ar import load_models, package
from scripts.sync_data import DATA

ROOT = Path(__file__).resolve().parents[1]
BASE = "704bace4e6cfa11a778099503dbf5cfa6ece1a7a"
V2 = "8f9c09e13a4e9e2c82e752a80ce763c948cc5626"
VERSIONS = {"colmap-sparse-v1": BASE, "colmap-surface-v1": BASE, "colmap-surface-v2": V2}
PROFILE = "burger-profile-v1"
MASK = "colmap-food-pre-v1"
VERSIONS[PROFILE] = "55888bb7ab24d7a93d59847705842afe14043567"
VERSIONS[MASK] = "fcefebfe390f688f580b78aef34ea110bdb1d427"
PROFILES = DATA / "reference" / "profiles"

MASK_SCRIPT = """
from pathlib import Path
import sys
from PIL import Image
from ai.food_mask import segment, save_png

masks = Path("masks")
masks.mkdir()
for file in sorted(Path(sys.argv[1]).glob("*.jpg")):
    with Image.open(file) as image:
        mask = segment(image, "plate-contrast-v1")
        save_png(mask.food, masks / (file.name + ".png"))
"""


def model_dir(level):
    return "model" if level in {MASK, "colmap-sparse-v1"} else "output"


BURGER = DATA / "restored/2026-12-16.1/real-food-pilot/2026-12-16-burgers/tray"
RUNS = DATA / "playground"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sources(level):
    if level == PROFILE:
        return ["ai/burger_profile.py", "scripts/surface.py", "ai/ar_model.py", "ai/textured_ar.py"]
    if level == MASK:
        return ["scripts/engines.py", "ai/food_mask.py"]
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


def meter(location):
    """Place today's measuring wrapper beside a historical engine without changing the engine."""
    hashes = {}
    for name in ("backend/measured_run.py", "training/resources.py"):
        path = location / name
        path.parent.mkdir(exist_ok=True)
        (path.parent / "__init__.py").touch()
        path.write_bytes((ROOT / name).read_bytes())
        hashes[name] = digest(path)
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
        sparse = model_dir(level) == "model"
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
        if level == PROFILE:
            key = digest(inputs / "00.jpg")
            recipe = PROFILES / (key + ".json")
            if not recipe.is_file():
                trial["reason"] = "No reviewed landmarks for this first photo."
                return
            (directory / "profile.json").write_bytes(recipe.read_bytes())
            args = ["ai.burger_profile", str(inputs / "00.jpg"), str(output), ident]
        if level == MASK:
            args.extend(["--mask-dir", "masks"])
            trial["preprocessing"] = "plate-contrast-v1"
            trial["sources"]["mask_runner"] = sha256(MASK_SCRIPT.encode()).hexdigest()
        trial["measured_by"] = meter(directory)
        trial["command"] = [arg.replace(str(folder), "{trial}") for arg in args]
        with (directory / "log.txt").open("xb") as log:
            if level == MASK:
                masks = subprocess.run(
                    [sys.executable, "-c", MASK_SCRIPT, str(inputs)],
                    cwd=directory,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=180,
                    env={**os.environ, "PYTHONPATH": ""},
                )
                if masks.returncode:
                    trial["reason"] = "mask_error"
                    return
            result = subprocess.run(
                [sys.executable, "-m", "backend.measured_run", "resources.json", *args],
                cwd=directory,
                stdin=subprocess.DEVNULL,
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
        usage = measured_run.read(directory / "resources.json")
        if usage is not None:
            trial["resources"] = usage


class Playground:
    def __init__(self, store, *, read_only=False):
        self.store = store
        self.read_only = read_only
        self.current = None
        if not read_only:
            RUNS.mkdir(parents=True, exist_ok=True)

    def submit(self, photos=None, levels=None):
        levels = [v for v in VERSIONS if v != PROFILE] if levels is None else levels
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
                if (
                    PROFILE in levels
                    and not (PROFILES / (recorded[0]["input_sha256"] + ".json")).is_file()
                ):
                    raise ValueError(
                        "Profile preview requires reviewed landmarks. Uncheck it for new images."
                    )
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
                        loaded = load_models(directory / model_dir(level))
                    except (ValueError, OSError, KeyError, TypeError, AttributeError):
                        continue
                    for entry in loaded:
                        if entry.ident == trial.get("model") and entry.manifest[
                            "files"
                        ] == trial.get("files"):
                            yield entry
