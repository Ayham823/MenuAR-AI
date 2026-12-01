"""Coordinate, depth and incremental state contract tests."""

import math
import unittest
from dataclasses import replace

from stage04_fixtures import (
    CAMERA,
    GRID,
    IDENTITY,
    SESSION,
    UNKNOWN,
    artifact,
    event,
    spatial,
    update,
)

from ai.contracts.capture import (
    CaptureDisposition,
    CaptureGate,
    CaptureScreen,
    ImageGrid,
    MaskKind,
    MaskRef,
)
from ai.contracts.core import ContractError, Knowledge, Observation
from ai.contracts.reconstruction import PreviewPhase, ReconstructionInput
from ai.contracts.spatial import (
    CameraPose,
    DepthKind,
    DepthRef,
    Frame,
    FrameKind,
    LengthUnit,
    PinholeIntrinsics,
    SpatialInput,
)


class GeometryTests(unittest.TestCase):
    def test_camera_to_session_transform_order(self):
        rotation = ((1, 0, 0), (0, -1, 0), (0, 0, -1))
        pose = CameraPose(CAMERA, SESSION, rotation, (1, 2, 3))
        self.assertEqual(pose.to_session((3, 4, 5)), (4, -2, -2))

    def test_rotation_and_unit_validation(self):
        reflection = ((1, 0, 0), (0, 1, 0), (0, 0, -1))
        scaling = ((1, 0, 0), (0, 2, 0), (0, 0, 1))
        for invalid in (reflection, scaling):
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                CameraPose(CAMERA, SESSION, invalid, (0, 0, 0))
        with self.assertRaises(ContractError):
            CameraPose(CAMERA, replace(SESSION, unit=LengthUnit.METRE), IDENTITY, (0, 0, 0))
        with self.assertRaises(ContractError):
            CameraPose(SESSION, CAMERA, IDENTITY, (0, 0, 0))

    def test_depth_distinguishes_camera_z_and_ray_range(self):
        camera = Frame("metric-camera", FrameKind.CAMERA, LengthUnit.METRE)
        intrinsics = PinholeIntrinsics(GRID, 2, 2, 3, 2, artifact("calibration"))
        z_depth = DepthRef(
            artifact("depth"),
            event().original,
            camera,
            GRID,
            DepthKind.CAMERA_Z,
            LengthUnit.MILLIMETRE,
            artifact("validity"),
        )
        ray_depth = replace(z_depth, kind=DepthKind.RAY_RANGE, unit=LengthUnit.CENTIMETRE)
        self.assertEqual(z_depth.to_camera_point(intrinsics, 5, 2, 500), (0.5, 0.0, 0.5))
        x, y, z = ray_depth.to_camera_point(intrinsics, 5, 2, 100)
        self.assertAlmostEqual(x, 1 / math.sqrt(2))
        self.assertAlmostEqual(z, x)
        self.assertEqual(y, 0)

    def test_invalid_depth_and_intrinsics_are_rejected(self):
        with self.assertRaises(ContractError):
            PinholeIntrinsics(GRID, math.nan, 2, 3, 2, artifact("calibration"))
        with self.assertRaises(ContractError):
            DepthRef(
                artifact("depth"),
                event().original,
                CAMERA,
                GRID,
                DepthKind.CAMERA_Z,
                LengthUnit.METRE,
                artifact("validity"),
            )
        intrinsics = PinholeIntrinsics(GRID, 2, 2, 3, 2, artifact("calibration"))
        depth = DepthRef(
            artifact("depth"),
            event().original,
            CAMERA,
            GRID,
            DepthKind.CAMERA_Z,
            LengthUnit.SCENE,
            artifact("validity"),
        )
        for x, y, sample in ((8, 2, 1), (1, 2, 0), (1, 2, math.inf)):
            with self.subTest(sample=sample), self.assertRaises(ContractError):
                depth.to_camera_point(intrinsics, x, y, sample)
        differently_sized = replace(intrinsics, grid=ImageGrid(7, 7))
        with self.assertRaises(ContractError):
            depth.to_camera_point(differently_sized, 2, 2, 1)
        with self.assertRaises(ContractError):
            LengthUnit.SCENE.metres(10)

    def test_invalid_capture_and_mask_metadata(self):
        with self.assertRaises(ContractError):
            ImageGrid(True, 4)
        with self.assertRaises(ContractError):
            replace(event(), captured_at=event().captured_at.replace(tzinfo=None))
        with self.assertRaises(ContractError):
            MaskRef(artifact("mask"), event().original, GRID, MaskKind.COMPONENT)
        with self.assertRaises(ContractError):
            replace(spatial(), observation=UNKNOWN)
        with self.assertRaises(ContractError):
            replace(spatial(), assessment=replace(spatial().assessment, gate=CaptureGate.SCREENING))

    def test_spatial_context_requires_earlier_views_in_the_same_session_frame(self):
        prior = spatial()
        later = replace(event(), image_id="image-2", sequence=2, original=artifact("original-2"))
        gate = replace(prior.assessment, event=later, gate=CaptureGate.SCREENING)
        screen = CaptureScreen(gate, UNKNOWN, UNKNOWN, UNKNOWN)
        request = SpatialInput(screen, SESSION, (prior,))
        self.assertFalse(request.matches_result(prior))
        for views in (
            (prior, prior),
            (
                replace(
                    prior,
                    assessment=replace(
                        prior.assessment, event=replace(event(), session_id="other")
                    ),
                ),
            ),
        ):
            with self.subTest(views=views), self.assertRaises(ContractError):
                SpatialInput(screen, SESSION, views)
        with self.assertRaises(ContractError):
            SpatialInput(screen, replace(SESSION, identifier="other-frame"), (prior,))

    def test_collecting_and_preview_transitions(self):
        collecting = update()
        preview = update(sequence=2, preview=True)
        self.assertEqual(collecting.after.phase, PreviewPhase.COLLECTING)
        self.assertIsNone(collecting.after.geometry.value)
        self.assertEqual(preview.after.phase, PreviewPhase.PREVIEW)
        self.assertEqual(ReconstructionInput(spatial(2), preview.before).before, preview.before)
        with self.assertRaises(ContractError):
            replace(preview.after, preview_criteria_evidence=None)
        with self.assertRaises(ContractError):
            replace(collecting.after, checkpoint=None)
        with self.assertRaises(ContractError):
            ReconstructionInput(spatial(2), preview.after)

    def test_preview_requires_multiple_distinct_accepted_images_and_criteria(self):
        with self.assertRaisesRegex(ContractError, "at least two"):
            update(preview=True)
        two_images = update(sequence=2)
        self.assertEqual(two_images.after.phase, PreviewPhase.COLLECTING)
        self.assertIsNone(two_images.after.geometry.value)
        with self.assertRaisesRegex(ContractError, "duplicate image"):
            replace(
                update(sequence=2, preview=True).after, accepted_image_ids=("image-1", "image-1")
            )

    def test_reconstruction_revision_agrees_with_accepted_image_history(self):
        state = update(sequence=2, preview=True).after
        for revision in (0, 1, 3, 10):
            with self.subTest(revision=revision), self.assertRaisesRegex(ContractError, "revision"):
                replace(state, revision=revision)
        with self.assertRaises(ContractError):
            replace(state, accepted_image_ids=["image-1", "image-2"])

    def test_invalid_reconstruction_transitions(self):
        transition = update()
        rejection = replace(spatial().assessment, disposition=CaptureDisposition.REJECTED)
        with self.assertRaises(ContractError):
            ReconstructionInput(replace(spatial(), assessment=rejection), transition.before)
        with self.assertRaises(ContractError):
            replace(transition, assessment=rejection)
        with self.assertRaises(ContractError):
            replace(transition, after=replace(transition.after, revision=3))
        with self.assertRaises(ContractError):
            replace(
                transition, after=replace(transition.after, accepted_image_ids=("other-image",))
            )

    def test_observation_requires_evidence_or_reason(self):
        with self.assertRaises(ContractError):
            Observation(Knowledge.MEASURED, 2, "synthetic")
        with self.assertRaises(ContractError):
            Observation(Knowledge.UNKNOWN, 0, "unavailable")
        with self.assertRaises(ContractError):
            Observation.unknown(" ")
