"""Publish a bounded private P03 study in the existing capture and artifact store."""

import argparse
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time
from typing import Literal

from pydantic import Field

from ai.contracts.capture import ImageGrid
from ai.contracts.core import ArtifactRef, ContractError
from ai.contracts.spatial import PinholeIntrinsics
from backend.errors import Fault
from backend.schemas import Command, Digest, IDField
from backend.services import Service
from backend.settings import Settings
from backend.stage09_worker import pin
from backend.storage import SPATIAL_STUDY_MEDIA, ArtifactStore
from backend.triposr_runtime import _approved_bytes
from backend.wire import canonical, decode_packet
from training.blender_png import decode_pixels
from training.resources import peak_rss_bytes

OPERATION = "p03.spatial.study.v1"
PAIR_PREVIEW = "menuar.p03.pair-preview-release.v1"


class Asset(Command):
    identifier: IDField
    sha256: Digest


class View(Command):
    capture_id: IDField
    original_sha256: Digest
    calibrated_png: Asset | None = None
    calibration: Asset


class Calibration(Command):
    model: Literal["rectified-pinhole"]
    width: int = Field(ge=24, le=1024)
    height: int = Field(ge=24, le=1024)
    fx: float = Field(gt=0, le=8192)
    fy: float = Field(gt=0, le=8192)
    cx: float
    cy: float


class StudyRelease(Command):
    schema_id: Literal["menuar.p03.study-release.v1", "menuar.p03.pair-preview-release.v1"]
    study_id: IDField
    scope: IDField
    operator: IDField
    session: IDField
    classification: Literal["private_calibrated_food", "authored_synthetic"]
    rights_receipt_sha256: Digest
    reviewer: str = Field(min_length=1, max_length=120)
    custodian: str = Field(min_length=1, max_length=120)
    views: list[View] = Field(min_length=2, max_length=8)
    issued_at: datetime
    expires_at: datetime
    retain_until: datetime

    def authorize(self, *, authored):
        if (self.classification == "authored_synthetic") != authored:
            raise Fault(403, "spatial_study_classification_forbidden")
        pair_preview = self.schema_id == PAIR_PREVIEW
        if (pair_preview and len(self.views) != 2) or (not pair_preview and len(self.views) < 4):
            raise Fault(422, "spatial_study_release_view_count")
        dates = self.issued_at, self.expires_at, self.retain_until
        if any(t.utcoffset() is None for t in dates) or not (
            self.issued_at
            <= datetime.now(UTC)
            < self.expires_at
            <= self.retain_until
            <= self.issued_at + timedelta(days=30)
            and self.expires_at - self.issued_at <= timedelta(days=7)
        ):
            raise Fault(403, "spatial_study_release_inactive")
        if len({v.capture_id for v in self.views}) != len(self.views) or len(
            {v.original_sha256 for v in self.views}
        ) != len(self.views):
            raise Fault(422, "spatial_study_duplicate_capture")


def _asset(records, ref, kind, media):
    data = records.read("artifacts", ref.identifier)
    if data["sha256"] != ref.sha256 or data["kind"] != kind or data["media_type"] not in media:
        raise Fault(422, "spatial_study_asset_mismatch")
    return records.download(ref.identifier)


def _load(release, records, *, authored):
    release.authorize(authored=authored)
    principal = records.principal
    if (principal.audience, principal.purpose, principal.role, records.identity) != (
        "research",
        "development",
        "operator",
        release.operator,
    ):
        raise Fault(403, "spatial_study_scope_forbidden")
    records.session(release.session, for_write=True)
    inputs = []
    sequence = 0
    for view in release.views:
        row = records.read_image(release.session, view.capture_id)
        event = decode_packet("e01.input", row["event"])
        if (
            event.session_id != release.session
            or event.image_id != view.capture_id
            or event.original.sha256 != view.original_sha256
            or row["status"] == "rejected"
            or event.sequence <= sequence
        ):
            raise Fault(422, "spatial_study_capture_mismatch")
        sequence = event.sequence
        original, _ = _asset(records, event.original, "image", {"image/png", "image/jpeg"})
        ref = (
            event.original
            if view.calibrated_png is None
            else ArtifactRef(**view.calibrated_png.model_dump())
        )
        rgb, _ = _asset(records, ref, "image", {"image/png"})
        cal, _ = _asset(records, view.calibration, "manifest", {"application/json"})
        try:
            cfg = Calibration.model_validate_json(cal)
        except ValueError as error:
            raise Fault(422, "spatial_study_invalid_calibration") from error
        grid = ImageGrid(cfg.width, cfg.height)
        if ref == event.original and grid != event.grid:
            raise Fault(422, "spatial_study_grid_mismatch")
        if not (0 <= cfg.cx < grid.width_px and 0 <= cfg.cy < grid.height_px):
            raise Fault(422, "spatial_study_invalid_principal_point")
        inputs.append((event, ref, cfg, rgb, sha256(original).hexdigest()))
    return tuple(inputs)


def _decode_views(inputs, release):
    seen = set()
    for (event, ref, cfg, rgb, _), view in zip(inputs, release.views, strict=True):
        cal = ArtifactRef(**view.calibration.model_dump())
        grid = ImageGrid(cfg.width, cfg.height)
        camera = PinholeIntrinsics(grid, cfg.fx, cfg.fy, cfg.cx, cfg.cy, cal)
        if len(rgb) < 33 or rgb[25] not in (0, 2):
            raise Fault(422, "spatial_study_png_profile")
        try:
            data = decode_pixels(rgb, cfg.width, cfg.height, bits=8, color=rgb[25], axis=1024)
        except ValueError as error:
            raise Fault(422, "spatial_study_invalid_calibrated_png") from error
        channels = 3 if rgb[25] == 2 else 1
        fingerprint = (grid.width_px, grid.height_px, channels, sha256(data).digest())
        if fingerprint in seen:
            raise Fault(422, "spatial_study_duplicate_calibrated_pixels")
        seen.add(fingerprint)
        yield event, ref, camera, channels, data


def preflight_study(service, token, release: StudyRelease, *, authored=False):
    """Validate existing scoped inputs and report media grids without publishing a study."""
    inputs = service.read(
        token,
        release.scope,
        lambda records: _load(release, records, authored=authored),
        private=True,
    )
    grids = [
        {"width_px": camera.grid.width_px, "height_px": camera.grid.height_px, "channels": channels}
        for _, _, camera, channels, _ in _decode_views(inputs, release)
    ]
    release.authorize(authored=authored)
    return {"status": "inputs_verified", "classification": release.classification, "views": grids}


def _runtime(files):
    from training.stage06_demo import provenance

    head, _, lock, system = provenance()
    root = Path(__file__).resolve().parents[1]
    return {
        "commit": head,
        "cpu_lock_sha256": lock,
        "system": system,
        "module_sha256": {
            name: sha256((root / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in files
        },
    }


def _payload(increment, evidence):
    from ai.next_view import METHOD, rank_views

    cloud = increment.cloud
    try:
        next_views = [asdict(item) for item in rank_views(cloud, evidence)]
    except ContractError:
        next_views = []
    return {
        "revision": len(cloud.images),
        "poses": [asdict(pose) for pose in cloud.poses],
        "views": [asdict(view) for view in cloud.images],
        "tracks": [
            {
                "view_indices": track.views,
                "pixels": track.pixels,
                "position": track.point.position,
                "reprojection_px": track.point.reprojection_px,
            }
            for track in cloud.tracks
        ],
        "pose_candidates": increment.pose_candidates,
        "extended_tracks": increment.extended_tracks,
        "new_tracks": increment.new_tracks,
        "rejected_observations": increment.rejected_observations,
        "bundle_robust_cost_before": increment.bundle_cost_before,
        "bundle_robust_cost_after": increment.bundle_cost_after,
        "next_view_method": METHOD,
        "next_views": next_views,
    }


def run_study(service, token, release: StudyRelease, approved_digest, *, authored=False):
    import torch

    from ai.incremental import FEATURE_PROFILE, reconstruct_sequence
    from ai.multiview import CalibratedImage

    def current_inputs(records):
        return _load(release, records, authored=authored)

    inputs = service.read(token, release.scope, current_inputs, private=True)
    modules = (
        "ai/capture_guidance.py",
        "ai/multiview.py",
        "ai/incremental.py",
        "ai/next_view.py",
        "backend/spatial_study.py",
        "training/blender_png.py",
    )
    runtime = _runtime(modules)
    started, cpu = perf_counter(), process_time()
    images, rasters, originals = [], [], []
    for event, ref, camera, channels, data in _decode_views(inputs, release):
        tensor = (
            torch.frombuffer(bytearray(data), dtype=torch.uint8)
            .reshape(camera.grid.height_px, camera.grid.width_px, channels)
            .float()
        )
        gray = tensor[..., 0] if channels == 1 else tensor @ torch.tensor((0.2126, 0.7152, 0.0722))
        images.append(CalibratedImage(event.image_id, ref, camera))
        originals.append({"capture_id": event.image_id, "original": asdict(event.original)})
        rasters.append(gray / 255)
    rejected = []
    try:
        increments = reconstruct_sequence(
            images, rasters, session_id=release.session, rejected=rejected
        )
    except ContractError as error:
        raise Fault(422, "spatial_study_initial_pair_rejected") from error
    files = [
        _payload(
            inc,
            tuple(
                dict.fromkeys(
                    pin
                    for img in inc.cloud.images
                    for pin in (img.source, img.intrinsics.calibration)
                )
            ),
        )
        for inc in increments
    ]
    from ai.capture_guidance import decide, evidence

    captured_at = {image.identifier: index for index, image in enumerate(images, start=1)}
    history = []
    for index, (snapshot, increment) in enumerate(zip(files, increments, strict=True)):
        history.append(evidence(increment))
        attempts = captured_at[increment.cloud.images[-1].identifier]
        if index == len(files) - 1:
            attempts = len(inputs)
        snapshot["capture_guidance"] = decide(snapshot["next_views"], history, attempts)
    receipt = {
        "study_id": release.study_id,
        "session_id": release.session,
        "classification": release.classification,
        "study_mode": "calibrated_pair_preview" if release.schema_id == PAIR_PREVIEW else "study",
        "physical_scale": "unknown",
        "geometry": {"pixels": "observed", "positions": "inferred", "surface": "unknown"},
        "feature_profile": FEATURE_PROFILE,
        "custodian": release.custodian,
        "release_sha256": approved_digest,
        "rights_receipt_sha256": release.rights_receipt_sha256,
        "retained_until": release.retain_until.isoformat(),
        "runtime": runtime | {"torch": str(torch.__version__), "threads": torch.get_num_threads()},
        "elapsed_s": perf_counter() - started,
        "cpu_s": process_time() - cpu,
        "peak_rss_bytes": peak_rss_bytes(),
        "captures": originals,
        "rejected_views": rejected,
    }

    def publish(records):
        if current_inputs(records) != inputs or _runtime(modules) != runtime:
            raise Fault(409, "spatial_study_inputs_or_runtime_changed")
        saved = []
        for value in files:
            document = value | {"parent": saved[-1]["snapshot"] if saved else None}
            ref = pin(records.publish_spatial_study(canonical(document).encode("ascii")))
            saved.append({"revision": value["revision"], "snapshot": asdict(ref)})
        return receipt | {"revisions": saved}

    return service.write(
        token,
        release.scope,
        OPERATION,
        release.study_id,
        {"release_sha256": approved_digest},
        publish,
        private=True,
    )


def owned_study(records, study):
    if (records.principal.audience, records.principal.purpose) != ("research", "development"):
        raise Fault(403, "spatial_study_scope_forbidden")
    row = records.connection.execute(
        """SELECT response_json FROM idempotency
           WHERE scope_id = ? AND identity_id = ? AND operation = ? AND key = ?""",
        (records.scope, records.identity, OPERATION, study),
    ).fetchone()
    if row is None:
        raise Fault(404, "spatial_study_unavailable")
    receipt = json.loads(row[0])
    records.session(receipt["session_id"], for_write=True)
    if datetime.now(UTC) >= datetime.fromisoformat(receipt["retained_until"]):
        raise Fault(404, "spatial_study_unavailable")
    return receipt


def study_snapshot(records, study, revision):
    receipt = owned_study(records, study)
    entry = next((r for r in receipt["revisions"] if r["revision"] == revision), None)
    if entry is None:
        raise Fault(404, "spatial_study_revision_unavailable")
    ref = ArtifactRef(**entry["snapshot"])
    row = records.read("artifacts", ref.identifier)
    if row["sha256"] != ref.sha256 or row["media_type"] != SPATIAL_STUDY_MEDIA:
        raise Fault(409, "spatial_study_snapshot_changed")
    return records.store.read(ref.identifier, ref.sha256, row["size_bytes"])


def study_image(records, study, capture_id):
    receipt = owned_study(records, study)
    for item in receipt["captures"]:
        if item["capture_id"] == capture_id:
            return _asset(
                records, ArtifactRef(**item["original"]), "image", {"image/png", "image/jpeg"}
            )
    raise Fault(404, "spatial_study_capture_unavailable")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument(
        "--check-only", action="store_true", help="validate approved inputs without reconstruction"
    )
    args = parser.parse_args()
    digest = os.environ.get("MENUAR_P03_APPROVED_SHA256", "")
    try:
        release = StudyRelease.model_validate_json(_approved_bytes(args.release, digest))
        release.authorize(authored=False)
        settings = Settings.from_environment()
        service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
        service.require_ready()
        token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
        if args.check_only:
            result = preflight_study(service, token, release) | {"release_sha256": digest}
        else:
            import torch

            torch.set_num_threads(2)
            result = run_study(service, token, release, digest)
    except (Fault, OSError, ValueError) as error:
        parser.exit(
            2,
            (error.code if isinstance(error, Fault) else "spatial_study_preflight_blocked") + "\n",
        )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
