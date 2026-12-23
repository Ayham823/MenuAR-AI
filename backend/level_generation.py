"""Opt-in local runner for immutable image-to-3D version trials."""

import base64
import binascii
import json
import logging
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic
from uuid import UUID, uuid4

from backend import measured_run
from backend.diagnostics import log_cause
from backend.operations import log_event
from scripts.phone_ar import load_models, package

LEVEL = "colmap-sparse-v1"
ENGINE_VERSIONS = {"pycolmap": "4.2.1", "pillow": "13.0.0"}
MIN_IMAGES = 4
MAX_IMAGES = 24
MAX_IMAGE_BYTES = 8 * 1024**2
MAX_PHOTO_BYTES = 40 * 1024**2
MAX_BODY_BYTES = 56 * 1024**2
TIMEOUT = 300


class GenerationBusy(Exception):
    """The local CPU worker already has a run."""


def prepare(value, directory):
    """Save original JPEG bytes and derived oriented inputs with shared ordering."""
    from PIL import Image, ImageOps

    if not isinstance(value, list) or not MIN_IMAGES <= len(value) <= MAX_IMAGES:
        raise ValueError(f"Select {MIN_IMAGES}–{MAX_IMAGES} JPEG photos.")
    originals, inputs = directory / "original", directory / "input"
    originals.mkdir()
    inputs.mkdir()
    recorded = []
    total = 0
    for number, item in enumerate(value):
        if not isinstance(item, str) or len(item) > ((MAX_IMAGE_BYTES + 2) // 3) * 4:
            raise ValueError("Each photo must be a JPEG under 8 MiB.")
        try:
            raw = base64.b64decode(item, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Invalid JPEG upload encoding.") from exc
        digest = sha256(raw).hexdigest()
        total += len(raw)
        if total > MAX_PHOTO_BYTES:
            raise ValueError("The total size of all photos must be at most 40 MiB.")
        if len(raw) > MAX_IMAGE_BYTES or any(photo["sha256"] == digest for photo in recorded):
            raise ValueError("Use distinct JPEG photos under 8 MiB per photo.")
        filename = f"{number:02d}.jpg"
        try:
            with Image.open(BytesIO(raw), formats=("JPEG",)) as image:
                if image.width * image.height > 16_000_000:
                    raise ValueError("Each photo must be at most 16 megapixels.")
                oriented = ImageOps.exif_transpose(image).convert("RGB")
                oriented.thumbnail((1600, 1600))
                oriented.save(inputs / filename, format="JPEG", quality=92)
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError("The JPEG could not be decoded.") from exc
        (originals / filename).write_bytes(raw)
        recorded.append(
            {
                "name": filename,
                "sha256": digest,
                "input_sha256": sha256((inputs / filename).read_bytes()).hexdigest(),
            }
        )
    return recorded


class Generation:
    def __init__(self, root: Path):
        self.root = (root / "generation" / LEVEL).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = Lock()
        self.current: UUID | None = None

    def directory(self, run_id: UUID) -> Path:
        return self.root / run_id.hex

    def read(self, run_id: UUID) -> dict | None:
        path = self.directory(run_id) / "run.json"
        try:
            receipt = json.loads(path.read_text("utf-8"))
        except FileNotFoundError:
            return None
        if receipt["status"] == "processing" and self.current != run_id:
            return receipt | {"status": "interrupted"}
        return receipt

    def recent(self) -> list[dict]:
        receipts = sorted(
            self.root.glob("*/run.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        return [
            record for path in receipts if (record := self.read(UUID(path.parent.name))) is not None
        ]

    def submit(self, photos) -> UUID:
        if not self.lock.acquire(blocking=False):
            raise GenerationBusy
        run_id = uuid4()
        directory = self.directory(run_id)
        self.current = run_id
        engine = Path(__file__).resolve().parents[1] / "scripts" / "engines.py"
        receipt = {
            "id": run_id.hex,
            "level": LEVEL,
            "status": "processing",
            "created_at": datetime.now(UTC).isoformat(),
            "engine_source_sha256": sha256(engine.read_bytes()).hexdigest(),
        }
        try:
            with TemporaryDirectory(dir=self.root) as temporary:
                staging = Path(temporary)
                receipt["photos"] = prepare(photos, staging)
                self.write(staging, receipt)
                staging.rename(directory)
            Thread(target=self.run, args=(run_id, receipt), daemon=True).start()
        except Exception:
            self.current = None
            self.lock.release()
            raise
        return run_id

    @staticmethod
    def write(directory: Path, receipt: dict) -> None:
        scratch = directory / ".run.tmp"
        scratch.write_text(json.dumps(receipt, indent=2), "utf-8")
        scratch.replace(directory / "run.json")

    def run(self, run_id: UUID, receipt: dict) -> None:
        started = monotonic()
        directory = self.directory(run_id)
        output = directory / "engine"
        try:
            with (directory / "engine.log").open("wb") as log:
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "backend.measured_run",
                        str(directory / "resources.json"),
                        "scripts.engines",
                        "sfm",
                        str(directory / "input"),
                        str(output),
                        "--camera-mode",
                        "SINGLE",
                        "--cpu-profile",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=TIMEOUT,
                    check=False,
                    env={**os.environ, "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"},
                )
            if result.returncode not in (0, 2):
                raise ValueError("engine_failed")
            summary = json.loads((output / "summary.json").read_text("utf-8"))
            receipt.update(engine=summary["engine"], options=summary["options"])
            if not summary["models"]:
                receipt.update(status="failed", reason="no_registered_model")
                return
            best = max(summary["models"], key=lambda model: (model["registered"], model["points"]))
            if best["registered"] < 3 or best["points"] < 4:
                receipt.update(status="failed", reason="insufficient_geometry", metrics=best)
                return
            model_id = f"run-{run_id.hex}"
            package(
                output / best["ply"],
                directory / "model",
                ident=model_id,
                title="COLMAP sparse reconstruction",
                data_class="preview",
                representation="sparse_points",
                source=f"Private {LEVEL} run {run_id.hex}",
                note="Sparse CPU preview. Unknown physical scale and no measured geometry accuracy.",
                level=LEVEL,
            )
            receipt.update(status="succeeded", model=model_id, metrics=best)
        except subprocess.TimeoutExpired:
            receipt.update(status="failed", reason="engine_timeout")
        except Exception:
            logging.getLogger(__name__).exception("Generation failed for %s", run_id.hex)
            receipt.update(status="failed", reason="processing_failed")
        finally:
            receipt["elapsed_seconds"] = round(monotonic() - started, 2)
            resources = measured_run.read(directory / "resources.json")
            if resources is not None:
                receipt["resources"] = resources
            if receipt.get("reason") == "processing_failed":
                cause = log_cause(directory / "engine.log")
                if cause is not None:
                    receipt["cause"] = cause
            try:
                self.write(directory, receipt)
                log_event(
                    "generation_finished",
                    run_id=run_id.hex,
                    level=LEVEL,
                    status=receipt["status"],
                    reason=receipt.get("reason"),
                    cause=receipt.get("cause"),
                    elapsed_seconds=receipt["elapsed_seconds"],
                    resources=resources,
                )
            finally:
                self.current = None
                self.lock.release()

    def model(self, ident: str):
        if not ident.startswith("run-"):
            return None
        try:
            run_id = UUID(hex=ident[4:])
        except ValueError:
            return None
        receipt = self.read(run_id)
        if receipt is None or receipt.get("model") != ident or receipt["status"] != "succeeded":
            return None
        return next(iter(load_models(self.directory(run_id) / "model")), None)
