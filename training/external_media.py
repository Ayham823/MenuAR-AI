"""Lock-free dependency profile for small, explicitly supported external format subsets."""

import csv
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import isfinite
from struct import iter_unpack, unpack_from

from ai.contracts.capture import ImageGrid
from ai.contracts.spatial import CameraPose, Frame, FrameKind, LengthUnit, Mat3, Vec3
from training.blender_png import SIGNATURE, decode_pixels
from training.dataset_ingest import Calibration
from training.dataset_media import luma_signature, read_pnm
from training.external_dataset import MAX_ITEM_BYTES, NATIVE_ITEM_BYTES, Group, stable_ancestor
from training.records import ResearchError, decode, require

FOODKIT_RECORD = "stage14.foodkit-subset-mapping"
CAMERA_RECORD = "stage14.external-camera"
DISH = re.compile(r"dish_[0-9]{10}")
INGREDIENT = re.compile(r"ingr_[0-9]{10}")
VIDEO = re.compile(rb"YUV4MPEG2 W([0-9]{1,3}) H([0-9]{1,3}) F([0-9]{1,3}):([0-9]{1,3}) Ip C444")


@dataclass(frozen=True, slots=True)
class FoodKitMapping:
    object_id: str
    label: str
    reported_mass_g: float | None
    reported_volume_ml: float | None
    reported_volume_uncertainty_ml: float | None
    reference_method: str | None
    geometry_unit: LengthUnit | None
    depth_unit_m: float | None
    mask_labels: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class CameraInput:
    convention: str
    width: int
    height: int
    fx_px: float
    fy_px: float
    cx_px: float
    cy_px: float
    rotation: Mat3
    translation: Vec3
    translation_unit: LengthUnit


def _number(value, maximum: float = 100_000.0) -> float:
    number = float(value)
    require(isfinite(number) and 0 <= number <= maximum, "external_invalid_measurement")
    return number


def _text(value: str) -> str:
    require(
        0 < len(value) <= 120 and value == value.strip() and value.isprintable(),
        "external_invalid_label",
    )
    return value


def _nutrition(raw: bytes, group: str) -> dict:
    try:
        records = list(csv.reader(raw.decode("utf-8-sig").splitlines(), strict=True))
    except csv.Error as error:
        raise ResearchError("nutrition5k_csv_format") from error
    require(len(records) == 1, "nutrition5k_selected_row_required")
    row = records[0]
    require(
        len(row) >= 7 and row[0] == group and DISH.fullmatch(group),
        "nutrition5k_dish_mapping",
    )
    # The pinned publisher CSV starts ingredients at column seven. Earlier
    # reviewed companion rows may include the explicit count described in the README.
    if INGREDIENT.fullmatch(row[6]) is not None:
        first_ingredient = 6
        count = (len(row) - first_ingredient) // 7
    else:
        first_ingredient = 7
        try:
            count = int(row[6])
        except ValueError as error:
            raise ResearchError("nutrition5k_ingredient_count") from error
    require(
        1 <= count <= 32 and len(row) == first_ingredient + count * 7,
        "nutrition5k_ingredient_count",
    )
    ingredients = []
    for start in range(first_ingredient, len(row), 7):
        code, name, grams, kcal, fat, carb, protein = row[start : start + 7]
        require(INGREDIENT.fullmatch(code) is not None, "nutrition5k_ingredient_id")
        ingredients.append(
            dict(
                ingredient=code,
                label=_text(name),
                mass_g=_number(grams),
                kcal=_number(kcal),
                fat_g=_number(fat),
                carb_g=_number(carb),
                protein_g=_number(protein),
            )
        )
    kcal, grams, fat, carb, protein = map(_number, row[1:6])
    return dict(
        reported_kcal=kcal,
        reported_mass_g=grams,
        reported_fat_g=fat,
        reported_carb_g=carb,
        reported_protein_g=protein,
        ingredients=ingredients,
    )


def _foodkit(raw: bytes, group: str) -> FoodKitMapping:
    record = decode(raw, FOODKIT_RECORD, FoodKitMapping)
    require(record.object_id == group, "foodkit_object_mapping")
    _text(record.label)
    require(
        (record.reference_method is None) == (record.reported_volume_ml is None)
        and (
            record.reported_volume_uncertainty_ml is None or record.reported_volume_ml is not None
        ),
        "foodkit_reference_pair",
    )
    if record.reference_method is not None:
        _text(record.reference_method)
    for value in (
        record.reported_mass_g,
        record.reported_volume_ml,
        record.reported_volume_uncertainty_ml,
    ):
        if value is not None:
            require(_number(value) > 0, "foodkit_nonpositive_reference")
    require(
        record.mask_labels == tuple(sorted(set(record.mask_labels)))
        and 1 <= len(record.mask_labels) <= 64
        and record.mask_labels[0] == 0
        and record.mask_labels[-1] <= 255,
        "foodkit_mask_taxonomy",
    )
    if record.depth_unit_m is not None:
        require(0 < _number(record.depth_unit_m) <= 0.01, "foodkit_depth_scale")
    return record


def _raster(raw: bytes, role: str, *, native=False) -> tuple[int, int, bytes]:
    axis, byte_limit = (1920, NATIVE_ITEM_BYTES) if native else (640, MAX_ITEM_BYTES)
    color, bits = {"rgb": (2, 8), "mask": (0, 8), "depth": (0, 16)}[role]
    if raw.startswith(SIGNATURE):
        require(len(raw) >= 33, "external_invalid_png")
        w, h = unpack_from(">II", raw, 16)
        require(w >= 9 and h >= 8, "external_grid_size")
        return (
            w,
            h,
            decode_pixels(raw, w, h, bits=bits, color=color, axis=axis, byte_limit=byte_limit),
        )
    raster = read_pnm(
        raw,
        channels=3 if color == 2 else 1,
        maximum=2**bits - 1,
        axis=axis,
        byte_limit=byte_limit,
    )
    return raster.grid.width_px, raster.grid.height_px, raster.pixels


def _image_quality(w: int, h: int, pixels: bytes) -> tuple[dict, dict]:
    # Use the canonical raster pixels instead of storage encoding to catch mirrored copies.
    luma = [
        (77 * r + 150 * g + 29 * b) // 256
        for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3], strict=True)
    ]
    return _luma_quality(w, h, luma), {
        "sha256": sha256(f"rgb8:{w}:{h}:".encode("ascii") + pixels).hexdigest(),
        "perceptual": luma_signature(luma, w, h),
    }


def _luma_quality(w: int, h: int, luma) -> dict:
    clipped = sum(value in (0, 255) for value in luma)
    contrast = max(luma) - min(luma)
    flags = []
    if contrast < 20:
        flags.append("low_contrast")
    if 4 * clipped > len(luma):
        flags.append("clipped_luma")
    return dict(
        width=w,
        height=h,
        contrast=contrast,
        clipped=clipped,
        mean_luma=round(sum(luma) / len(luma), 6),
        flags=flags,
    )


def _camera(raw: bytes, source: str, group: str, width: int, height: int) -> dict:
    spec = decode(raw, CAMERA_RECORD, CameraInput)
    require((spec.width, spec.height) == (width, height), "external_camera_grid")
    if spec.convention == "arkit-camera-to-world" and source == "foodkit":
        # Session is ARKit's right-handed Y-up world; reverse camera up and back columns.
        rotation = tuple((x, -y, -z) for x, y, z in spec.rotation)
    else:
        require(spec.convention == "menuar-camera-to-session", "external_pose_convention")
        rotation = spec.rotation
    pose = CameraPose(
        Frame(group + "-camera", FrameKind.CAMERA, LengthUnit.METRE),
        Frame(group + "-session", FrameKind.SESSION, LengthUnit.METRE),
        rotation,
        tuple(spec.translation_unit.metres(v) for v in spec.translation),
    )
    return asdict(
        Calibration(ImageGrid(width, height), spec.fx_px, spec.fy_px, spec.cx_px, spec.cy_px, pose)
    )


def _video(raw: bytes) -> tuple[dict, list[dict]]:
    header, sep, _ = raw[:129].partition(b"\n")
    match = VIDEO.fullmatch(header)
    require(bool(sep) and match is not None, "external_video_profile")
    w, h, rate_num, rate_den = map(int, match.groups())
    require(
        9 <= w <= 256 and 8 <= h <= 256 and 0 < rate_num <= 240 and 0 < rate_den,
        "external_video_geometry",
    )
    frame = 3 * w * h + 6
    body = raw[len(header) + 1 :]
    count, remainder = divmod(len(body), frame)
    require(1 <= count <= 16 and remainder == 0, "external_video_frame_limit")
    observations, signatures = [], []
    for start in range(0, len(body), frame):
        require(body[start : start + 6] == b"FRAME\n", "external_video_frame_marker")
        begin = start + 6
        yuv = body[begin : begin + 3 * w * h]
        # Y4M supplies YUV. Its exact hash keeps this profile separate from decoded RGB.
        luma = yuv[: w * h]
        observations.append(_luma_quality(w, h, luma))
        signatures.append(
            dict(
                sha256=sha256(f"yuv444:{w}:{h}:".encode("ascii") + yuv).hexdigest(),
                perceptual=luma_signature(luma, w, h),
            )
        )
    return dict(
        frames=count, rate_num=rate_num, rate_den=rate_den, frame_quality=observations
    ), signatures


def _geometry(raw: bytes, role: str, unit: LengthUnit) -> dict:
    vertices, faces = [], []
    for row in raw.decode("ascii").splitlines():
        if not row or row.startswith("#"):
            continue
        tokens = row.split()
        require(len(tokens) == (4 if role == "mesh" else 3), "external_geometry_record")
        if role == "mesh" and tokens[0] == "f":
            require(len(faces) < 8192, "external_geometry_face_limit")
            faces.append(tuple(int(part) for part in tokens[1:]))
        else:
            require(
                (role == "points" or tokens[0] == "v") and len(vertices) < 4096,
                "external_geometry_vertex",
            )
            values = tuple(unit.metres(float(part)) for part in tokens[-3:])
            require(all(isfinite(x) and abs(x) <= 100 for x in values), "external_geometry_bounds")
            vertices.append(values)
    require(
        bool(vertices)
        and (role != "mesh" or bool(faces))
        and all(
            len(set(face)) == 3 and min(face) >= 1 and max(face) <= len(vertices) for face in faces
        ),
        "external_mesh_topology",
    )
    return dict(
        vertices=len(vertices),
        triangles=len(faces),
        metre_bounds=[(min(a), max(a)) for a in zip(*vertices, strict=True)],
    )


def normalize(
    source: str, group: Group, assets: dict[str, bytes], *, fixture=False, native=False
) -> dict:
    require(
        stable_ancestor(source, group.group_id) in group.ancestors, "external_identity_ancestry"
    )
    food = _foodkit(assets["metadata"], group.group_id) if source == "foodkit" else None
    metadata = asdict(food) if food is not None else _nutrition(assets["metadata"], group.group_id)
    result = dict(
        group_id=group.group_id,
        ancestors=list(group.ancestors),
        metadata=metadata,
        signatures=[],
        eligible_targets=[],
        references="authored_format_example" if fixture else "publisher_reported_unqualified",
    )
    if "rgb" in assets:
        w, h, pixels = _raster(assets["rgb"], "rgb", native=native)
        quality, signature = _image_quality(w, h, pixels)
        result.update(rgb=quality, signatures=[signature])
        if "camera" in assets:
            result["camera"] = _camera(assets["camera"], source, group.group_id, w, h)
        result["annotation"] = dict(
            state="review_existing_mask" if "mask" in assets else "prepare_manual_mask",
            image_sha256=signature["sha256"],
            requires_human_review=True,
        )
        if "mask" in assets:
            mw, mh, labels = _raster(assets["mask"], "mask", native=native)
            classes = food.mask_labels if food is not None else (0, 255)
            require((mw, mh) == (w, h) and set(labels) <= set(classes), "external_mask_alignment")
            result["annotation"]["pixel_counts"] = {str(x): labels.count(x) for x in classes}
        if "depth" in assets:
            dw, dh, depth = _raster(assets["depth"], "depth", native=native)
            require((dw, dh) == (w, h), "external_depth_alignment")
            values = [x for (x,) in iter_unpack(">H", depth) if x]
            if food is None:
                cap, scale = 4000, 0.0001
            else:
                require(food.depth_unit_m is not None, "foodkit_depth_scale_required")
                cap, scale = 65535, food.depth_unit_m
            require(values and max(values) <= cap, "external_depth_values")
            result["depth"] = dict(
                valid=len(values),
                clipped=values.count(cap),
                minimum_m=round(min(values) * scale, 6),
                maximum_m=round(max(values) * scale, 6),
                raw_unit_m=scale,
                registration="grid_only_pending_geometric_review",
            )
    if "video" in assets:
        result["video"], signatures = _video(assets["video"])
        result["signatures"].extend(signatures)
    for role in ("mesh", "points"):
        if role in assets:
            require(food is not None and food.geometry_unit is not None, "external_geometry_unit")
            result[role] = _geometry(assets[role], role, food.geometry_unit)
    return result
