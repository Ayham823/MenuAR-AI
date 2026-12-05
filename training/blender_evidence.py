"""Authored Blender output verification, independent of the renderer process."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from training.blender_geometry import (
    DISCLOSED_VIEWS,
    PROFILE,
    REGISTRY_VERSION,
    Mesh,
    build_job,
    mesh_for,
    project,
    projection_anchors,
    ray_hit,
    verify_mesh,
)
from training.blender_png import decode_rgb
from training.dataset_ingest import SHA256, FilePin, RuntimePins
from training.dataset_media import MediaReview, inspect_media, read_pnm
from training.records import canonical, finite, require

LAYERS = ("rgb.ppm", "semantic.pgm", "depth.pgm", "validity.pgm")
PROOF_LAYERS = ("instances.pgm", "observed.json", "preview.png")
VIEW_FILES = LAYERS + PROOF_LAYERS
FAMILY_SCHEMA = "stage14.blender-family"
PRIVATE_SCHEMA = "stage14.blender-held"
PROJECTION_TOLERANCE_PX = 0.001
COORDINATE_TOLERANCE_M = 1e-6
DEPTH_TOLERANCE_M = 0.001


def file_pin(data: bytes) -> FilePin:
    return FilePin(sha256(data).hexdigest(), len(data))


@dataclass(frozen=True, slots=True)
class RendererProfile:
    version: str
    executable_sha256: str
    worker_sha256: str
    profile: str = PROFILE
    archive_sha256: str | None = None

    def __post_init__(self) -> None:
        parts = self.version.split(".")
        require(
            len(parts) == 3
            and parts[:2] == ["4", "5"]
            and parts[2].isdigit()
            and all(
                SHA256.fullmatch(v) is not None
                for v in (self.executable_sha256, self.worker_sha256)
            )
            and self.profile == PROFILE
            and (self.archive_sha256 is None or SHA256.fullmatch(self.archive_sha256) is not None),
            "blender_runtime_profile",
        )


@dataclass(frozen=True, slots=True)
class ViewProof:
    camera_id: str
    files: tuple[FilePin, ...]
    checked_pixels: int
    visible_pixels: int
    max_depth_error_m: float
    max_projection_error_px: float
    evaluated_volume_m3: float

    def __post_init__(self) -> None:
        require(len(self.files) == len(VIEW_FILES), "blender_view_inventory")


@dataclass(frozen=True, slots=True)
class AttemptProof:
    number: int
    nonce: str
    camera_id: str
    held: bool
    view_sha256: str
    wall_s: float
    cpu_s: float
    memory_bytes: int
    scratch_bytes: int
    free_bytes: int

    def __post_init__(self) -> None:
        require(
            1 <= self.number <= 32
            and len(self.nonce) == 32
            and all(c in "0123456789abcdef" for c in self.nonce)
            and SHA256.fullmatch(self.view_sha256) is not None
            and finite(self.wall_s)
            and 0 < self.wall_s <= 300
            and finite(self.cpu_s)
            and self.cpu_s > 0
            and 0 < self.memory_bytes <= 6 * 1024**3
            and 0 < self.scratch_bytes <= 2 * 1024**3
            and self.free_bytes >= 5 * 1024**3,
            "blender_attempt_measurement",
        )


@dataclass(frozen=True, slots=True)
class ExecutionProof:
    runtime: RuntimePins
    attempts: tuple[AttemptProof, ...]


def view_digest(view: ViewProof) -> str:
    return sha256(canonical(asdict(view))).hexdigest()


@dataclass(frozen=True, slots=True)
class FamilyProof:
    family: str
    seed: int
    renderer: RendererProfile
    job_sha256: str
    held_manifest_sha256: str
    disclosed: tuple[ViewProof, ...]
    execution: ExecutionProof | None = None

    def __post_init__(self) -> None:
        require(
            len(self.disclosed) == DISCLOSED_VIEWS
            and all(
                SHA256.fullmatch(x) is not None
                for x in (self.job_sha256, self.held_manifest_sha256)
            ),
            "blender_family_manifest",
        )

    def job(self):
        job = build_job(self.family, self.seed, asdict(self.renderer))
        require(sha256(job_bytes(job)).hexdigest() == self.job_sha256, "blender_job_digest")
        require(
            tuple(row.camera_id for row in self.disclosed)
            == tuple(camera.camera_id for camera in job.cameras if not camera.held),
            "blender_disclosed_camera_scope",
        )
        if self.execution is not None:
            attempts = self.execution.attempts
            require(
                self.renderer.archive_sha256 is not None
                and len({row.nonce for row in attempts}) == len(job.cameras)
                and tuple(row.number for row in attempts)
                == tuple(sorted({row.number for row in attempts}))
                and tuple((row.camera_id, row.held) for row in attempts)
                == tuple((camera.camera_id, camera.held) for camera in job.cameras)
                and tuple(row.view_sha256 for row in attempts if not row.held)
                == tuple(view_digest(view) for view in self.disclosed),
                "blender_attempt_lineage",
            )
        else:
            require(self.renderer.archive_sha256 is None, "blender_actual_receipt_required")
        return job


def job_bytes(job) -> bytes:
    return canonical(
        {
            "schema": "stage14.blender_job",
            "registry": REGISTRY_VERSION,
            "version": 1,
            "payload": asdict(job),
        }
    )


def family_bytes(proof: FamilyProof) -> bytes:
    return canonical({"schema": FAMILY_SCHEMA, "version": 1, "payload": asdict(proof)})


def _maximum_error(actual, expected, reason: str) -> float:
    require(isinstance(actual, list) and len(actual) == len(expected), reason)
    if not expected:
        return 0.0
    if isinstance(expected[0], (list, tuple)):
        return max(_maximum_error(a, b, reason) for a, b in zip(actual, expected, strict=True))
    require(all(finite(x) for x in actual), reason)
    return max(abs(a - b) for a, b in zip(actual, expected, strict=True))


def _observations(
    data: bytes, scene, camera, renderer: RendererProfile, attempt: str | None
) -> tuple[float, float]:
    require(len(data) <= 64 * 1024, "blender_observed_size")
    try:
        observed = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ValueError("blender_observed_invalid") from error
    keys = {"version", "engine", "device", "threads", "origin", "axes", "projections", "meshes"}
    if attempt is not None:
        keys.add("attempt")
    require(
        isinstance(observed, dict)
        and observed.keys() == keys
        and observed.get("attempt") == attempt
        and isinstance(observed["version"], str)
        and observed["version"].partition(" ")[0] == renderer.version
        and observed["engine"] == "CYCLES"
        and observed["device"] == "CPU"
        and type(observed["threads"]) is int
        and observed["threads"] == 1,
        "blender_observed_runtime",
    )
    require(
        _maximum_error(observed["origin"], camera.pose.translation, "blender_camera_origin")
        <= COORDINATE_TOLERANCE_M
        and _maximum_error(
            observed["axes"], tuple(zip(*camera.pose.rotation, strict=True)), "blender_camera_axes"
        )
        <= COORDINATE_TOLERANCE_M,
        "blender_camera_transform",
    )
    anchors = tuple(project(camera, point) for point in projection_anchors(scene))
    pixel_error = _maximum_error(
        [row[:2] for row in observed["projections"]]
        if isinstance(observed["projections"], list)
        and all(isinstance(row, list) for row in observed["projections"])
        else [],
        tuple(p[:2] for p in anchors),
        "blender_projection_shape",
    )
    _maximum_error(observed["projections"], anchors, "blender_projection_shape")
    # Compare z separately because projection uses pixels on the first two axes.
    z_error = max(
        abs(actual[2] - expected[2])
        for actual, expected in zip(observed["projections"], anchors, strict=True)
    )
    require(
        pixel_error <= PROJECTION_TOLERANCE_PX and z_error <= COORDINATE_TOLERANCE_M,
        "blender_projection_mismatch",
    )
    expected_meshes = mesh_for(scene)
    require(
        isinstance(observed["meshes"], list) and len(observed["meshes"]) == len(expected_meshes),
        "blender_mesh_inventory",
    )
    extracted = []
    for actual, expected in zip(observed["meshes"], expected_meshes, strict=True):
        require(
            isinstance(actual, dict)
            and actual.get("instance") == expected.instance
            and actual.get("quads") == [list(face) for face in expected.quads]
            and _maximum_error(actual.get("vertices"), expected.vertices, "blender_mesh_vertices")
            <= COORDINATE_TOLERANCE_M,
            "blender_mesh_mismatch",
        )
        extracted.append(
            Mesh(
                expected.instance,
                tuple(tuple(vertex) for vertex in actual["vertices"]),
                expected.quads,
            )
        )
    return pixel_error, verify_mesh(scene, tuple(extracted), volume_tolerance=1e-8)[
        "mesh_volume_m3"
    ]


def verify_view(
    scene, camera, renderer: RendererProfile, data: dict[str, bytes], *, attempt: str | None = None
) -> tuple[ViewProof, MediaReview]:
    require(data.keys() == set(VIEW_FILES), "blender_view_inventory")
    pins = tuple(file_pin(data[name]) for name in VIEW_FILES)
    review = inspect_media(*(data[name] for name in LAYERS), metres=0.001)
    require(
        review.grid == camera.intrinsics.grid and review.quality.foreground > 0,
        "blender_render_grid",
    )
    labels = read_pnm(data["instances.pgm"], channels=1, maximum=255)
    mask = read_pnm(data["semantic.pgm"], channels=1, maximum=255)
    depth = read_pnm(data["depth.pgm"], channels=1, maximum=65535)
    visible = {box.instance for box in scene.boxes}
    require(
        labels.grid == review.grid
        and set(labels.pixels) <= {0, *visible}
        and all(bool(x) == bool(y) for x, y in zip(labels.pixels, mask.pixels, strict=True))
        and review.quality.valid_depth == review.quality.foreground,
        "blender_segmentation_registration",
    )
    count, maximum, expected_foreground = 0, 0.0, 0
    width, height = review.grid.width_px, review.grid.height_px
    for y in range(3, height, 8):
        for x in range(3, width, 8):
            index = y * width + x
            expected_label, metric = ray_hit(scene, camera, x, y)
            measured = int.from_bytes(depth.pixels[2 * index : 2 * index + 2], "big") / 1000
            error = abs(measured - metric)
            require(labels.pixels[index] == expected_label, "blender_analytic_visibility_mismatch")
            require(error <= DEPTH_TOLERANCE_M, "blender_analytic_depth_mismatch")
            count += 1
            expected_foreground += bool(expected_label)
            maximum = max(maximum, error)
    require(expected_foreground >= 4, "blender_insufficient_visible_anchors")
    projection_error, volume = _observations(
        data["observed.json"], scene, camera, renderer, attempt
    )
    rgb = read_pnm(data["rgb.ppm"], channels=3, maximum=255)
    require(decode_rgb(data["preview.png"], width, height) == rgb.pixels, "blender_rgb_mismatch")
    return ViewProof(
        camera.camera_id, pins, count, review.quality.foreground, maximum, projection_error, volume
    ), review
