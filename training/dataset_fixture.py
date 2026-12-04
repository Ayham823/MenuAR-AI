"""Deterministic authored raster and camera-contract fixtures, without reprojection truth."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from ai.contracts.capture import ImageGrid
from ai.contracts.core import ArtifactRef
from ai.contracts.spatial import CameraPose, Frame, FrameKind, LengthUnit
from training.dataset_ingest import (
    INPUT_SCHEMA,
    SOURCES,
    Batch,
    Calibration,
    FilePin,
    SampleInput,
    SourceProfile,
)
from training.dataset_media import MediaReview, inspect_media
from training.records import canonical, require

INDEX = "batch.json"
FIXTURE_SOURCE = SOURCES[0]
WIDTH, HEIGHT = 16, 12
ROTATION = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))


def batch_bytes(batch: Batch) -> bytes:
    return canonical({"schema": INPUT_SCHEMA, "version": 1, "payload": asdict(batch)})


def fixture(
    scope: str,
    dataset_id: str,
    *,
    seed: int,
    validation_percent: int = 25,
    revision: int = 1,
    parent: ArtifactRef | None = None,
) -> tuple[Batch, dict[str, bytes]]:
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("fixture_seed")
    payloads = {}

    def pin(data: bytes) -> FilePin:
        digest = sha256(data).hexdigest()
        payloads[digest] = data
        return FilePin(digest, len(data))

    samples = []
    for family, (width_m, z_mm) in enumerate(((0.097, 400), (0.194, 650))):
        group = f"plane-{family}"
        session = Frame(group, FrameKind.SESSION, LengthUnit.METRE)
        fx = 20.0
        columns = round(width_m * fx / (z_mm / 1000))
        # The shifted masks exercise raster correspondence within each view.
        # Their offsets are authored independently of the camera translations.
        for view in range(2):
            identifier = f"{group}-view-{view}"
            camera = Frame(identifier, FrameKind.CAMERA, LengthUnit.METRE)
            pose = CameraPose(camera, session, ROTATION, (view * 0.01, 0.0, 0.0))
            rgb, mask, depth = bytearray(), bytearray(), bytearray()
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    visible = 3 + view <= x < 3 + view + columns and 2 <= y < 9
                    ramp = x if not family else WIDTH - 1 - x
                    value = 24 + 12 * ramp + (seed % 13) + 3 * view
                    rgb.extend((value, value + int(visible) * 3, value))
                    mask.append(255 if visible else 0)
                    depth.extend((z_mm if visible else 0).to_bytes(2, "big"))
            grid = ImageGrid(WIDTH, HEIGHT)
            header = f"{WIDTH} {HEIGHT}\n".encode("ascii")
            binary_mask = pin(b"P5\n" + header + b"255\n" + mask)
            samples.append(
                SampleInput(
                    identifier,
                    group,
                    Calibration(grid, fx, fx, 7.5, 5.5, pose),
                    pin(b"P6\n" + header + b"255\n" + rgb),
                    binary_mask,
                    pin(b"P5\n" + header + b"65535\n" + depth),
                    binary_mask,
                    width_m,
                )
            )
    batch = Batch(
        scope,
        dataset_id,
        FIXTURE_SOURCE.source_id,
        FIXTURE_SOURCE.version,
        revision,
        parent,
        seed,
        validation_percent,
        tuple(samples),
    )
    return batch, payloads


class AuthoredPlanes:
    @property
    def profile(self) -> SourceProfile:
        return FIXTURE_SOURCE

    def prepare(self, batch: Batch, payloads: dict[str, bytes]) -> tuple[MediaReview, ...]:
        expected, authored = fixture(
            batch.scope,
            batch.dataset_id,
            seed=batch.seed,
            validation_percent=batch.validation_percent,
            revision=batch.revision,
            parent=batch.parent,
        )
        require(batch == expected and payloads == authored, "authored_fixture_mismatch")
        return tuple(
            inspect_media(*(payloads[pin.sha256] for pin in sample.files()), metres=0.001)
            for sample in batch.samples
        )


def generate(directory: Path, scope: str, dataset_id: str, **options) -> Batch:
    batch, payloads = fixture(scope, dataset_id, **options)
    directory.mkdir()
    for digest, data in sorted(payloads.items()):
        with (directory / f"{digest}.pnm").open("xb") as output:
            output.write(data)
    with (directory / INDEX).open("xb") as output:
        output.write(batch_bytes(batch))
    return batch
