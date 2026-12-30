"""Immutable local comparisons using the same prepared frames for each revision."""

import base64
import json
import logging
import os
import subprocess
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from uuid import uuid4

from backend import engine_catalog, measured_run
from backend.atomic import read_json, write_json
from backend.level_generation import GenerationBusy, prepare
from backend.operations import log_event
from scripts.phone_ar import load_models, package
from scripts.sync_data import DATA

ROOT = Path(__file__).resolve().parents[1]
# One JSON file per version in configs/engines; see backend/engine_catalog.py.
ENGINES = engine_catalog.load()
VERSIONS = {ident: engine.commit for ident, engine in ENGINES.items()}
BASE = VERSIONS["colmap-sparse-v1"]
V2 = VERSIONS["colmap-surface-v2"]
PROFILE = "burger-profile-v1"
MASK = "colmap-food-pre-v1"
PACKAGES = ("pillow", "pycolmap", "numpy", "scipy", "opencv-python-headless", "scikit-image")
VERIFIED_SECONDS = 300
logger = logging.getLogger(__name__)
PROFILES = DATA / "reference" / "profiles"

# Runs an engine unchanged and keeps its cameras and its current step for the geometry check.
TRACE = "ai/engine_trace.py"
TRACED = {"ai/surface.py", "ai/textured_ar.py"}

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
    return ENGINES[level].model_dir


BURGER = DATA / "restored/2026-12-16.1/real-food-pilot/2026-12-16-burgers/tray"
RUNS = DATA / "playground"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sources(level):
    return list(ENGINES[level].sources)


def checkout(level, location):
    """Materialize the selected source paths at the recorded object IDs."""
    return materialize(VERSIONS[level], sources(level), location)


def materialize(commit, names, location):
    """Write files of one commit into a folder that can run them. Returns their digests."""
    hashes = {}
    for name in names:
        data = subprocess.check_output(
            ["git", "show", commit + ":" + name], cwd=ROOT, stderr=subprocess.PIPE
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
    write_json(folder / "trial.json", record)


def verified_batch(inputs, photos):
    """Bind a run to the exact ordered JPEG set, including its filenames."""
    expected = [f"{i:02d}.jpg" for i in range(len(photos))]
    if not photos or [item["name"] for item in photos] != expected:
        return None
    try:
        if (
            inputs.is_symlink()
            or inputs.is_junction()
            or sorted(path.name for path in inputs.iterdir()) != expected
        ):
            return None
        receipt = sha256()
        for item in photos:
            path = inputs / item["name"]
            if path.is_symlink() or not path.is_file():
                return None
            value = digest(path)
            if value != item["input_sha256"]:
                return None
            receipt.update(f"{path.name}:{value}\n".encode("ascii"))
        return receipt.hexdigest()
    except OSError:
        return None


cancelled = ContextVar("product_job_cancelled", default=None)


def run_measured(args, *, timeout, **kwargs):
    stopped = cancelled.get()
    if stopped is None:
        return subprocess.run(args, timeout=timeout, **kwargs)
    deadline = monotonic() + timeout
    if stopped():
        return subprocess.CompletedProcess(args, -1)
    with subprocess.Popen(args, **kwargs) as process:
        try:
            while process.poll() is None:
                if stopped():
                    process.kill()
                    break
                if monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(args, timeout)
                try:
                    process.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
        return subprocess.CompletedProcess(args, process.returncode)


def run_engine(folder, level, trial, photos):
    start = monotonic()
    engine = ENGINES[level]
    directory = folder / level
    directory.mkdir()
    trial["status"] = "failed"
    try:
        trial["sources"] = checkout(level, directory)
        inputs = folder / "input"
        batch = verified_batch(inputs, photos)
        if batch is None:
            trial["reason"] = "input_changed"
            return
        trial["batch_sha256"] = batch
        trial["input_count"] = 1 if "{first_photo}" in engine.command else len(photos)
        ident = "trial-" + folder.name + "-" + level
        sparse = engine.result == engine_catalog.SPARSE
        output = directory / "output"
        args = engine.arguments(inputs=inputs, output=output, ident=ident)
        if engine.prepare == engine_catalog.REVIEWED_PROFILE:
            key = digest(inputs / "00.jpg")
            recipe = PROFILES / (key + ".json")
            if not recipe.is_file():
                trial["reason"] = "No reviewed landmarks for this first photo."
                return
            profile = directory / "profile.json"
            profile.write_bytes(recipe.read_bytes())
            trial["profile_sha256"] = digest(profile)
        if engine.prepare == engine_catalog.FOOD_MASK:
            trial["preprocessing"] = "plate-contrast-v1"
            trial["sources"]["mask_runner"] = sha256(MASK_SCRIPT.encode()).hexdigest()
        trial["measured_by"] = meter(directory)
        if engine.prepare == engine_catalog.OUTLINE:
            wrapper = "backend/outline_trial.py"
            target = directory / wrapper
            target.write_bytes((ROOT / wrapper).read_bytes())
            trial["sources"][wrapper] = digest(target)
            trial["preprocessing"] = "box-cut-v3"
            args[0] = "backend.outline_trial"
        trial["command"] = [arg.replace(str(folder), "{trial}") for arg in args]
        if not sparse and TRACED <= set(engine.sources):
            (directory / TRACE).write_bytes((ROOT / TRACE).read_bytes())
            trial["measured_by"][TRACE] = digest(directory / TRACE)
            args = ["ai.engine_trace", *args]
        with (directory / "log.txt").open("xb") as log:
            if engine.prepare == engine_catalog.FOOD_MASK:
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
            result = run_measured(
                [sys.executable, "-m", "backend.measured_run", "resources.json", *args],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=engine.timeout_seconds,
                env={
                    **os.environ,
                    "PYTHONPATH": "",
                    "OMP_NUM_THREADS": "2",
                    "OPENBLAS_NUM_THREADS": "2",
                },
            )
        if verified_batch(inputs, photos) != batch:
            trial["reason"] = "input_changed"
            return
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
        self._records = {}
        self._models = {}
        if not read_only:
            RUNS.mkdir(parents=True, exist_ok=True)

    def submit(self, photos=None, levels=None):
        levels = [v for v, e in ENGINES.items() if e.selected] if levels is None else levels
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
                    any(ENGINES[x].prepare == engine_catalog.REVIEWED_PROFILE for x in levels)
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
                        for name in dict.fromkeys(
                            (*PACKAGES, *(name for x in levels for name in ENGINES[x].packages))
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
                log_event(
                    "trial_finished",
                    trial=record["id"],
                    engine=level,
                    status=trial["status"],
                    reason=trial.get("reason"),
                    seconds=trial.get("seconds"),
                )
            self.back_up(folder, record["id"])
        except Exception:
            # The saved record then shows the trial as interrupted. Keep the cause in the log.
            logger.exception("Playground trial %s stopped", record["id"])
        finally:
            self.current = None
            self.store.lock.release()

    @staticmethod
    def back_up(folder, ident):
        """Copy a finished trial. A failed copy is reported and leaves the result as it is."""
        from scripts.playground_backup import BACKUPS, transfer

        try:
            transfer(folder, BACKUPS)
        except Exception as error:
            logger.exception("Playground trial %s has no backup", ident)
            log_event("trial_backup_failed", trial=ident, exception_type=type(error).__name__)

    def saved(self, path, info):
        """A saved record. The file is read again only after it changed."""
        signature = (info.st_mtime_ns, info.st_size)
        known = self._records.get(path)
        if known is None or known[0] != signature:
            known = self._records[path] = (signature, read_json(path))
        record = known[1]
        return {**record, "trials": {level: dict(t) for level, t in record["trials"].items()}}

    def history(self):
        found = []
        for path in RUNS.glob("*/trial.json"):
            try:
                found.append((path.stat(), path))
            except OSError:
                continue
        for gone in self._records.keys() - {path for _, path in found}:
            self._records.pop(gone, None)
        found.sort(key=lambda item: item[0].st_mtime, reverse=True)
        for info, path in found:
            try:
                record = self.saved(path, info)
                if record["id"] != path.parent.name:
                    continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            if record["id"] != self.current:
                for trial in record["trials"].values():
                    if trial["status"] in {"queued", "processing"}:
                        trial["status"] = "interrupted"
            yield record

    def verified(self, directory):
        """Packages of one trial. Hashes are checked again after any change or five minutes."""
        signature = tuple(
            sorted(
                (item.name, info.st_mtime_ns, info.st_size)
                for item in os.scandir(directory)
                for info in (item.stat(),)
            )
        )
        known = self._models.get(directory)
        if known is None or known[0] != signature or monotonic() >= known[1]:
            loaded = load_models(directory)
            known = self._models[directory] = (signature, monotonic() + VERIFIED_SECONDS, loaded)
        return known[2]

    def entries(self):
        for record in self.history():
            for level, trial in record["trials"].items():
                if level in VERSIONS and trial["status"] == "succeeded":
                    directory = RUNS / record["id"] / level
                    try:
                        loaded = self.verified(directory / model_dir(level))
                    except (ValueError, OSError, KeyError, TypeError, AttributeError):
                        continue
                    for entry in loaded:
                        if entry.ident == trial.get("model") and entry.manifest[
                            "files"
                        ] == trial.get("files"):
                            yield entry
