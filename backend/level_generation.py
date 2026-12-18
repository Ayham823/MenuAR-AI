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

from scripts.phone_ar import load_models, package

LEVEL = "colmap-sparse-v1"
LEVEL_V2 = "colmap-sparse-v2-foodmask"
# Immutable recipes. v2 adds training-free food masks to the same v1 engine settings.
RECIPES = {
    LEVEL: {"title": "COLMAP sparse reconstruction", "mask": None, "threads": 2},
    # One engine thread: the two-thread mapper registered 10-14 of the same 14 views across repeats.
    LEVEL_V2: {
        "title": "COLMAP sparse reconstruction, food masks",
        "mask": "food_post",
        "mask_method": "plate-contrast-v1",
        "threads": 1,
    },
}
MASK_KINDS = ("food", "plate")
# where: "pre" masks features before matching; "post" filters points after reconstruction.
MASK_VARIANTS = {
    "food_pre": ("pre", {"food"}),
    "plate_pre": ("pre", {"food", "plate"}),
    "food_post": ("post", {"food"}),
    "plate_post": ("post", {"food", "plate"}),
}
ENGINE_VERSIONS = {"pycolmap": "4.2.1", "pillow": "13.0.0"}
MIN_IMAGES = 4
MAX_IMAGES = 24
# A session grown by adding photos (adaptive capture) may hold more: only the new photos are
# uploaded, the earlier ones are reused from the verified run.
MAX_SESSION_IMAGES = 48
MAX_IMAGE_BYTES = 8 * 1024**2
MAX_PHOTO_BYTES = 40 * 1024**2
MAX_SESSION_BYTES = 160 * 1024**2
MAX_BODY_BYTES = 56 * 1024**2
TIMEOUT = 900  # 48 photos, exhaustive matching, one CPU thread
# One CPU reconstruction per process, whichever version requested it.
CPU_LOCK = Lock()


class GenerationBusy(Exception):
    """The local CPU worker already has a run."""


def prepare(value, directory, session: bool = False):
    """Save original JPEG bytes and derived oriented inputs with shared ordering.

    ``session`` is a run that adds photos to an earlier one: it may hold up to
    ``MAX_SESSION_IMAGES`` photos and ``MAX_SESSION_BYTES`` in total.
    """
    from PIL import Image, ImageOps

    most = MAX_SESSION_IMAGES if session else MAX_IMAGES
    budget = MAX_SESSION_BYTES if session else MAX_PHOTO_BYTES
    if not isinstance(value, list) or not MIN_IMAGES <= len(value) <= most:
        raise ValueError(f"Select {MIN_IMAGES}–{most} JPEG photos.")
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
        if total > budget:
            raise ValueError(
                f"The total size of all photos must be at most {budget // 1024**2} MiB."
            )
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


def write_masks(directory: Path, method: str) -> list[dict]:
    """Write food and food+plate masks (COLMAP PNG convention) for every prepared input."""
    from PIL import Image

    from ai import food_mask

    for kind in MASK_KINDS:
        (directory / "mask" / kind).mkdir(parents=True)
    recorded = []
    for path in sorted((directory / "input").glob("*.jpg")):
        with Image.open(path) as image:
            masks = food_mask.segment(image, method)
        entry = {"name": path.name, **masks.summary()}
        for kind, mask in zip(MASK_KINDS, (masks.food, masks.plate), strict=True):
            output = directory / "mask" / kind / f"{path.name}.png"
            food_mask.save_png(mask, output)
            entry[f"{kind}_sha256"] = sha256(output.read_bytes()).hexdigest()
        recorded.append(entry)
    return recorded


def filter_points(directory: Path, model: Path, ply: Path, keep: set[str]) -> dict:
    """Drop reconstructed points whose detections fall mostly outside the kept mask labels."""
    import numpy as np
    import pycolmap
    from PIL import Image

    from ai.food_mask import label_points

    masks = {
        kind: {
            path.name[: -len(".png")]: np.asarray(Image.open(path)) > 127
            for path in (directory / "mask" / kind).glob("*.png")
        }
        for kind in MASK_KINDS
    }
    reconstruction = pycolmap.Reconstruction(str(model))
    labels = label_points(reconstruction, masks["food"], masks["plate"])
    for point, label in labels.items():
        if label not in keep:
            reconstruction.delete_point3D(point)
    reconstruction.export_PLY(str(ply))
    counts = {k: sum(1 for v in labels.values() if v == k) for k in ("food", "plate", "background")}
    return {"labels": counts, "kept": reconstruction.num_points3D()}


class Generation:
    def __init__(self, root: Path, level: str = LEVEL):
        if level not in RECIPES:
            raise ValueError(f"Unknown generation version {level!r}.")
        self.level = level
        self.recipe = RECIPES[level]
        self.root = (root / "generation" / level).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = CPU_LOCK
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

    def originals(self, run_id: UUID) -> list[str]:
        """A finished run's original JPEGs, verified against its receipt, ready to resubmit."""
        receipt = self.read(run_id)
        if receipt is None or receipt["status"] == "processing":
            raise ValueError("The earlier result is not available.")
        kept = []
        for index, photo in enumerate(receipt["photos"]):
            raw = (self.directory(run_id) / "original" / f"{index:02d}.jpg").read_bytes()
            if sha256(raw).hexdigest() != photo["sha256"]:
                raise ValueError("An earlier photo no longer matches its recorded digest.")
            kept.append(base64.b64encode(raw).decode("ascii"))
        return kept

    def mask_view(self, run_id: UUID, index: int) -> bytes | None:
        """JPEG of one prepared photo with its saved food and plate masks shown on it.

        Every file is checked against the receipt first, so the view always matches what the
        engine used. None when the run kept no masks (v1) or the photo is out of range.
        """
        receipt = self.read(run_id)
        masks = (receipt or {}).get("mask", {}).get("images")
        if not masks or not 0 <= index < len(receipt["photos"]):
            return None
        from io import BytesIO

        import numpy as np
        from PIL import Image

        from ai.food_mask import overlay

        directory = self.directory(run_id)
        name = f"{index:02d}.jpg"
        entry = next((item for item in masks if item["name"] == name), None)
        if entry is None:
            return None
        files = {"input": directory / "input" / name}
        files |= {kind: directory / "mask" / kind / f"{name}.png" for kind in MASK_KINDS}
        raw = {kind: path.read_bytes() for kind, path in files.items()}
        expected = {"input": receipt["photos"][index]["input_sha256"]}
        expected |= {kind: entry[f"{kind}_sha256"] for kind in MASK_KINDS}
        if any(sha256(raw[kind]).hexdigest() != expected[kind] for kind in raw):
            raise ValueError("A saved photo or mask no longer matches its recorded digest.")
        with Image.open(BytesIO(raw["input"])) as image:
            food, plate = (
                np.asarray(Image.open(BytesIO(raw[kind])).convert("L")) > 127 for kind in MASK_KINDS
            )
            view = overlay(image, food, plate)
        buffer = BytesIO()
        view.save(buffer, format="JPEG", quality=88)
        return buffer.getvalue()

    def submit(self, photos, lineage: dict | None = None) -> UUID:
        """Start a run; ``lineage`` records the earlier run whose photos it reuses."""
        if not self.lock.acquire(blocking=False):
            raise GenerationBusy
        run_id = uuid4()
        directory = self.directory(run_id)
        self.current = run_id
        engine = Path(__file__).resolve().parents[1] / "scripts" / "engines.py"
        receipt = {
            "id": run_id.hex,
            "level": self.level,
            "status": "processing",
            "created_at": datetime.now(UTC).isoformat(),
            "engine_source_sha256": sha256(engine.read_bytes()).hexdigest(),
        }
        if lineage:
            # The earlier result stays untouched; this run only points back to it.
            receipt["lineage"] = lineage
        try:
            with TemporaryDirectory(dir=self.root) as temporary:
                staging = Path(temporary)
                added = bool(lineage) and lineage.get("kind") == "added"
                receipt["photos"] = prepare(photos, staging, session=added)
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
        variant = self.recipe["mask"]
        try:
            command = [
                sys.executable,
                "-m",
                "scripts.engines",
                "sfm",
                str(directory / "input"),
                str(output),
                "--camera-mode",
                "SINGLE",
                "--cpu-profile",
                "--threads",
                str(self.recipe["threads"]),
            ]
            if variant:
                from ai.food_mask import parameters

                masked = monotonic()
                method = self.recipe["mask_method"]
                masks = write_masks(directory, method)
                receipt["mask"] = {
                    "variant": variant,
                    "method": method,
                    "parameters": parameters(method),
                    "seconds": round(monotonic() - masked, 2),
                    "images": masks,
                }
                where, keep = MASK_VARIANTS[variant]
                if where == "pre":
                    kind = "food" if keep == {"food"} else "plate"
                    command += ["--mask-dir", str(directory / "mask" / kind)]
            with (directory / "engine.log").open("wb") as log:
                result = subprocess.run(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=TIMEOUT,
                    check=False,
                    env={
                        **os.environ,
                        "OMP_NUM_THREADS": str(self.recipe["threads"]),
                        "OPENBLAS_NUM_THREADS": str(self.recipe["threads"]),
                    },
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
            ply = output / best["ply"]
            if variant and MASK_VARIANTS[variant][0] == "post":
                ply = output / f"model{best['id']}-{variant}.ply"
                filtered = filter_points(
                    directory, output / "sparse" / str(best["id"]), ply, MASK_VARIANTS[variant][1]
                )
                receipt["mask"]["filter"] = filtered
                labels = filtered["labels"]
                total = max(sum(labels.values()), 1)
                receipt["food_metrics"] = {
                    "points_before_filter": best["points"],
                    "food_points_kept": filtered["kept"],
                    "plate_points_removed": labels["plate"],
                    "background_points_removed": labels["background"],
                    "non_food_share_removed": round(
                        (labels["plate"] + labels["background"]) / total, 4
                    ),
                    "mask_seconds": receipt["mask"]["seconds"],
                }
                if filtered["kept"] < 4:
                    receipt.update(status="failed", reason="no_food_points", metrics=best)
                    return
            model_id = f"run-{run_id.hex}"
            package(
                ply,
                directory / "model",
                ident=model_id,
                title=self.recipe["title"],
                data_class="preview",
                representation="sparse_points",
                source=f"Private {self.level} run {run_id.hex}",
                note="Sparse CPU preview. Unknown physical scale and no measured geometry accuracy.",
                level=self.level,
            )
            receipt.update(status="succeeded", model=model_id, metrics=best)
        except subprocess.TimeoutExpired:
            receipt.update(status="failed", reason="engine_timeout")
        except Exception:
            logging.getLogger(__name__).exception("Generation failed for %s", run_id.hex)
            receipt.update(status="failed", reason="processing_failed")
        finally:
            receipt["elapsed_seconds"] = round(monotonic() - started, 2)
            try:
                self.write(directory, receipt)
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
