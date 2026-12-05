"""Reconstruct development-only dataset rows from a disclosed Blender family receipt."""

from dataclasses import dataclass
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from training.blender_evidence import (
    LAYERS,
    PROOF_LAYERS,
    VIEW_FILES,
    FamilyProof,
    family_bytes,
    verify_view,
)
from training.blender_geometry import bounds, calibration, scene_for
from training.dataset_fixture import batch_bytes
from training.dataset_ingest import BLENDER_SOURCE, Batch, SampleInput
from training.dataset_media import MediaReview
from training.records import require

ARCHIVE_SCHEMA = "stage14.blender_admission"
SUPPORT_MIME = ("image/x-portable-graymap", "application/json", "image/png")


def make_batch(
    proof: FamilyProof,
    scope: str,
    dataset: str,
    revision: int,
    parent: ArtifactRef | None,
) -> Batch:
    job = proof.job()
    scene = scene_for(proof.family)
    low, high = bounds(scene)
    return Batch(
        scope,
        dataset,
        BLENDER_SOURCE.source_id,
        BLENDER_SOURCE.version,
        revision,
        parent,
        proof.seed,
        25,
        tuple(
            SampleInput(
                camera.camera_id,
                proof.family,
                calibration(camera),
                *view.files[: len(LAYERS)],
                high[0] - low[0],
            )
            for camera, view in zip(
                (v for v in job.cameras if not v.held), proof.disclosed, strict=True
            )
        ),
    )


def input_digest(batch: Batch, proof: FamilyProof) -> str:
    return sha256(batch_bytes(batch) + b"\n" + family_bytes(proof)).hexdigest()


@dataclass(frozen=True, slots=True)
class BlenderAdmission:
    proof: FamilyProof
    supporting: tuple[ArtifactRef, ...]


class AuthoredBlender:
    profile = BLENDER_SOURCE

    def __init__(self, proof: FamilyProof, supporting: dict[str, bytes], *, authorize=None):
        self.proof = proof
        self.supporting = supporting
        self.authorize = authorize

    def prepare(self, batch: Batch, payloads: dict[str, bytes]) -> tuple[MediaReview, ...]:
        job = self.proof.job()
        expected = make_batch(
            self.proof, batch.scope, batch.dataset_id, batch.revision, batch.parent
        )
        require(batch == expected, "blender_dataset_recipe_mismatch")
        scene = scene_for(self.proof.family)
        require(
            set(self.supporting) == {pin.sha256 for _, _, pin in self.support_pins()},
            "blender_support_inventory",
        )
        reviews = []
        for camera, receipt in zip(
            (v for v in job.cameras if not v.held), self.proof.disclosed, strict=True
        ):
            raw = {
                name: (payloads if name in LAYERS else self.supporting)[pin.sha256]
                for name, pin in zip(VIEW_FILES, receipt.files, strict=True)
            }
            attempt = None
            if self.proof.execution is not None:
                attempt = next(
                    row.nonce
                    for row in self.proof.execution.attempts
                    if row.camera_id == camera.camera_id
                )
            actual, review = verify_view(scene, camera, self.proof.renderer, raw, attempt=attempt)
            require(actual == receipt, "blender_validation_receipt_mismatch")
            reviews.append(review)
        return tuple(reviews)

    def support_pins(self):
        return tuple(
            (name, mime, pin)
            for view in self.proof.disclosed
            for name, mime, pin in zip(
                PROOF_LAYERS, SUPPORT_MIME, view.files[len(LAYERS) :], strict=True
            )
        )
