"""Adaptive capture: which extra photos to take after a run, and what the added photos filled.

Reads the camera positions of a finished run (``viewpoints``: centre, viewing direction and points
of every linked photo, and the table plane). Nothing is reconstructed again. From the cameras it
places the dish (the point nearest every viewing ray), fits the orbit plane, and gives each linked photo an
azimuth around the dish and an elevation above the orbit plane. The plan then lists concrete shots:

- ``retake``: a photo the engine could not link, or linked weakly;
- ``fill``: a point inside an open side between two linked photos;
- ``extend``: a point past either end of a one-sided arc, continuing the walk;
- ``height``: a second ring higher or lower than the first, when every photo has one height.

Azimuths are oriented so photo 1 is at 0 degrees and the photos run in the positive direction,
so "continue past photo 9" means "keep walking the way you walked". Every shot names the linked
photos it sits between or beside, so the user can stand there without any shared frame.

``progress`` compares a run made by adding photos to the same session (``lineage.kind ==
"added"``) with its parent. The two runs are separate reconstructions, so the parent azimuths are
mapped into the child with a circular fit (rotation and optional mirror) on the photos both runs
linked, and every parent shot is checked against the added photos. This is geometry in each
model's own arbitrary frame: a heuristic, not measured surface coverage.
"""

from math import atan2, cos, degrees, radians, sin
from pathlib import Path

WEAK_SHARE = 0.3  # a photo with under 30 % of the median photo's points is weakly linked
# Photos closer than this are one viewpoint (level L15: video frames without motion repeat a view).
SAME_VIEW_DEGREES = 0.5
# Target angle between neighbouring photos around the dish. On the Nutrition5k bread and olives
# replays (evaluation/real_food/ADAPTIVE-CAPTURE.md) 10 degree steps reached the whole recorded
# arc with every added photo strongly linked; 15 and 20 degree steps linked some new photos
# weakly (130-350 points against about 1,000) or at compressed positions.
STEP = 10.0
OPEN = STEP * 1.5  # an open side wider than this needs photos
FILLED = STEP / 2  # an added photo within this angle of a shot fills it
SAME_HEIGHT = 10.0  # photos whose elevations span less than this form one ring
RING_STEP = STEP * 2  # the second ring is sparser
LOW, HIGH = 25.0, 65.0  # suggested ring elevations above the orbit plane
MAX_SHOTS = 8  # one round asks for at most this many photos
MAX_SESSION = 48  # photos in one session, earlier rounds included
MIN_CURVE = 0.05  # orbit plane is undefined when cameras lie almost on a line
GROUND_SHARE = 0.15  # a point plane holding this share of the cloud may be the table or plate
HEIGHT_SPAN = 45.0  # below this arc the orbit plane, and so the elevation, is poorly fixed
ALIGN_LIMIT = 8.0  # mean mapping residual (degrees) above which progress is uncertain
METHOD = "orbit-gap-plan-v1"


def _wrap(angle: float) -> float:
    return angle % 360.0


def _diff(a: float, b: float) -> float:
    """Signed smallest angle from b to a, in (-180, 180]."""
    value = (a - b + 180.0) % 360.0 - 180.0
    return 180.0 if value == -180.0 else value


def viewpoints(model: Path) -> dict:
    """Cameras and table plane of a sparse model that an engine saved, for the run's record."""
    import pycolmap

    found = pycolmap.Reconstruction(str(model))
    images = sorted((found.image(i) for i in found.reg_image_ids()), key=lambda image: image.name)
    return {
        "ground": ground_plane(
            [point.xyz for point in found.points3D.values()],
            [image.projection_center() for image in images],
        ),
        "cameras": [
            {
                "name": image.name,
                "center": [round(float(v), 6) for v in image.projection_center()],
                "direction": [round(float(v), 6) for v in image.viewing_direction()],
                "points": image.num_points3D,
            }
            for image in images
        ],
    }


def _center(cameras, np):
    """Least-squares point closest to every viewing ray: the dish the photos look at."""
    system, target = np.zeros((3, 3)), np.zeros(3)
    for camera in cameras:
        ray = np.array(camera["direction"], float)
        ray /= np.linalg.norm(ray)
        projector = np.eye(3) - np.outer(ray, ray)
        system += projector
        target += projector @ np.array(camera["center"], float)
    return np.linalg.lstsq(system, target, rcond=None)[0]


def ground_plane(points, cameras=None, iterations: int = 256) -> dict | None:
    """Table plane of a sparse cloud: deterministic RANSAC, then a least-squares refit.

    A hypothesis scores its inliers (within 2 % of the cloud's median radius). With camera
    centres, it also loses two for every point on the far side of the plane from the cameras:
    the table is the lowest large plane, while a flat food top has the plate below it.
    Returns the unit normal, a point on the plane and the inlier share, or None for fewer than
    30 points.
    """
    import numpy as np

    points = np.asarray(points, float)
    if len(points) < 30:
        return None
    middle = np.median(points, axis=0)
    threshold = 0.02 * float(np.median(np.linalg.norm(points - middle, axis=1)) or 1.0)
    sites = None if cameras is None or not len(cameras) else np.asarray(cameras, float)
    rng = np.random.default_rng(0)
    best, best_score = None, -np.inf
    for _ in range(iterations):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        normal = np.cross(b - a, c - a)
        length = np.linalg.norm(normal)
        if length < 1e-12:
            continue
        normal /= length
        distance = (points - a) @ normal
        score = float(np.sum(np.abs(distance) < threshold))
        if sites is not None:
            side = np.sign(np.mean((sites - a) @ normal)) or 1.0
            score -= 2.0 * float(np.sum(side * distance < -threshold))
        if score > best_score:
            best, best_score = (normal, a), score
    if best is None:
        return None
    inliers = points[np.abs((points - best[1]) @ best[0]) < threshold]
    origin = inliers.mean(axis=0)
    normal = np.linalg.svd(inliers - origin)[2][2]
    share = float(np.mean(np.abs((points - origin) @ normal) < threshold))
    return {
        "normal": [round(float(v), 6) for v in normal],
        "point": [round(float(v), 6) for v in origin],
        "inlier_share": round(share, 4),
    }


def geometry(receipt: dict) -> dict | None:
    """Azimuth, elevation and distance of every linked photo, or None without poses.

    "Up" is the normal of the dominant point plane (the table or plate) when the engine saved
    one that holds at least ``GROUND_SHARE`` of the points; otherwise the axis of the cone the
    viewing positions lie on (smallest spread of the unit directions from the dish).
    """
    metrics = receipt.get("metrics") or {}
    cameras = metrics.get("cameras") or []
    names = [photo["name"] for photo in receipt.get("photos") or []]
    cameras = [camera for camera in cameras if camera.get("name") in names]
    if len(cameras) < 3 or any("direction" not in camera for camera in cameras):
        return None
    import numpy as np

    cameras.sort(key=lambda camera: names.index(camera["name"]))
    center = _center(cameras, np)
    offsets = np.array([camera["center"] for camera in cameras], float) - center
    units = offsets / np.maximum(np.linalg.norm(offsets, axis=1, keepdims=True), 1e-12)
    ground = metrics.get("ground")
    _, spread, axes = np.linalg.svd(units - units.mean(axis=0))
    plane = None
    if ground and ground.get("inlier_share", 0) >= GROUND_SHARE:
        plane = np.array(ground["normal"], float)
        plane /= np.linalg.norm(plane)
        heights = (np.array([c["center"] for c in cameras], float) - ground["point"]) @ plane
        # The table has every camera on one side; a food top or wall plane usually does not.
        if not (np.all(heights > 0) or np.all(heights < 0)):
            plane = None
    if plane is not None:
        normal, up, curved = plane, "ground", True
        # The dish is where the photos look at the table: the median of every viewing ray's
        # hit on the table plane. Near-parallel rays of a short arc make the ray-to-ray
        # least-squares centre slide along the rays; the table pins it.
        hits = []
        for camera in cameras:
            origin = np.array(camera["center"], float)
            ray = np.array(camera["direction"], float)
            facing = ray @ plane
            if abs(facing) > 1e-6:
                travel = ((np.array(ground["point"], float) - origin) @ plane) / facing
                if travel > 0:
                    hits.append(origin + travel * ray)
        if len(hits) >= 3:
            center = np.median(np.array(hits), axis=0)
            offsets = np.array([camera["center"] for camera in cameras], float) - center
    else:
        normal, up = axes[2], "cameras"
        curved = spread[0] > 0 and spread[1] / spread[0] >= MIN_CURVE
    # Elevation is measured towards the side the cameras are on (above the dish).
    if float(np.mean(offsets @ normal)) < 0:
        normal = -normal
    flat = offsets - np.outer(offsets @ normal, normal)
    first = flat[np.argmax(np.linalg.norm(flat, axis=1))]
    first = first / (np.linalg.norm(first) or 1.0)
    second = np.cross(normal, first)
    raw = [degrees(atan2(offset @ second, offset @ first)) for offset in offsets]
    # Orient: photo 1 at 0 degrees, and the walk from photo 1 to the last photo positive.
    base = raw[0]
    relative = [_wrap(angle - base) for angle in raw]
    steps = sum(_diff(relative[i + 1], relative[i]) for i in range(len(relative) - 1))
    sign = 1.0 if steps >= 0 else -1.0
    azimuths = [_wrap(sign * angle) for angle in relative]
    # Distinct viewpoints are counted by direction from the dish.
    views, repeated = [], []
    for camera, offset in zip(cameras, offsets, strict=True):
        ray = offset / (np.linalg.norm(offset) or 1.0)
        if all(
            degrees(np.arccos(np.clip(ray @ view, -1, 1))) >= SAME_VIEW_DEGREES for view in views
        ):
            views.append(ray)
        else:
            repeated.append(names.index(camera["name"]))
    photos = []
    for camera, offset, azimuth in zip(cameras, offsets, azimuths, strict=True):
        distance = float(np.linalg.norm(offset)) or 1.0
        elevation = degrees(np.arcsin(np.clip(offset @ normal / distance, -1.0, 1.0)))
        photos.append(
            {
                "index": names.index(camera["name"]),
                "azimuth": round(azimuth, 1),
                "elevation": round(float(elevation), 1),
                "distance": round(distance, 4),
                "points": int(camera.get("points", 0)),
            }
        )
    return {
        "center": [round(float(v), 6) for v in center],
        "axes": {
            "first": [round(float(v), 6) for v in first],
            "second": [round(float(v), 6) for v in second],
            "normal": [round(float(v), 6) for v in normal],
            "base_degrees": round(base, 4),
            "sign": sign,
        },
        "up": up,
        "curved": bool(curved),
        "photos": photos,
        "total": len(names),
        "distinct": len(views),
        "repeated": repeated,
    }


def _position(found: dict, azimuth: float, elevation: float, distance: float) -> list[float]:
    """Model-frame camera position for a shot (for 3D overlays), from the oriented axes."""
    axes = found["axes"]
    raw = radians(axes["sign"] * azimuth + axes["base_degrees"])  # undo the orientation
    flat = cos(radians(elevation)) * distance
    rise = sin(radians(elevation)) * distance
    return [
        round(c + flat * (cos(raw) * f + sin(raw) * s) + rise * n, 6)
        for c, f, s, n in zip(
            found["center"], axes["first"], axes["second"], axes["normal"], strict=True
        )
    ]


def _ordered(photos: list[dict]) -> list[dict]:
    return sorted(photos, key=lambda photo: (photo["azimuth"], photo["index"]))


def _shot(kind, text, found, azimuth=None, elevation=None, **extra) -> dict:
    shot = {"kind": kind, "text": text, **extra}
    if azimuth is not None:
        distances = sorted(photo["distance"] for photo in found["photos"])
        distance = distances[len(distances) // 2]
        shot.update(
            azimuth=round(_wrap(azimuth), 1),
            elevation=round(elevation, 1),
            position=_position(found, azimuth, elevation, distance),
        )
    return shot


def plan(receipt: dict) -> dict | None:
    """The next round of photos for a finished run, most useful first, and a stop decision."""
    photos = receipt.get("photos") or []
    if not photos or receipt.get("status") not in ("succeeded", "failed"):
        return None
    metrics = receipt.get("metrics") or {}
    if metrics and "cameras" not in metrics:
        return None  # saved before camera positions were recorded
    cameras = metrics.get("cameras") or []
    names = [photo["name"] for photo in photos]
    linked = {camera["name"] for camera in cameras}
    unlinked = [index for index, name in enumerate(names) if name not in linked]
    counts = sorted(camera.get("points", 0) for camera in cameras)
    median = counts[len(counts) // 2] if counts else 0
    weak = sorted(
        names.index(camera["name"])
        for camera in cameras
        if camera["name"] in names and camera.get("points", 0) < WEAK_SHARE * median
    )
    found = geometry(receipt)
    shots: list[dict] = []
    for index in unlinked if cameras else []:  # with no model at all, walking around comes first
        shots.append(
            _shot(
                "retake",
                f"Photo {index + 1} could not be linked to the others. Retake it from between its "
                "neighbours, with most of the dish also visible in the photo before it.",
                found,
                photo=index,
            )
        )
    for index in weak:
        shots.append(
            _shot(
                "retake",
                f"Photo {index + 1} shares few points with the model. Retake it from the same "
                "place, sharper and a little closer.",
                found,
                photo=index,
            )
        )
    summary = {
        "method": METHOD,
        "step_degrees": STEP,
        "total": len(names),
        "linked": len(names) - len(unlinked),
        "unlinked": unlinked,
        "weak": weak,
        "span_degrees": None,
        "largest_gap_degrees": None,
        "elevation_spread_degrees": None,
        "distinct": found and found["distinct"],
        "geometry": found,
    }
    if found is None or not found["curved"]:
        shots.append(
            _shot(
                "extend",
                "The linked photos do not yet go around the dish. Take photos while walking "
                f"around it, about every {STEP:.0f}°, keeping the whole dish in frame.",
                None,
            )
        )
        for number, shot in enumerate(shots[:MAX_SHOTS]):
            shot["label"] = chr(65 + number)
        return summary | {
            "shots": shots[:MAX_SHOTS],
            "more": max(0, len(shots) - MAX_SHOTS),
            "status": "continue",
        }
    # A weakly linked photo may sit at a wrong pose (bread: 76 points, placed 40 degrees off),
    # so it is asked again and does not count as covering its side.
    solid = [photo for photo in found["photos"] if photo["index"] not in weak] or found["photos"]
    ordered = _ordered(solid)
    gaps = []
    for i, photo in enumerate(ordered):
        after = ordered[(i + 1) % len(ordered)]
        gaps.append(((after["azimuth"] - photo["azimuth"]) % 360.0, photo, after))
    if not any(width for width, _, _ in gaps):  # every photo stands on one side
        gaps[-1] = (360.0, ordered[-1], ordered[0])
    largest = max(gaps, key=lambda gap: gap[0])
    elevations = [photo["elevation"] for photo in solid]
    spread = max(elevations) - min(elevations)
    mean_elevation = sum(elevations) / len(elevations)
    summary.update(
        span_degrees=round(360.0 - largest[0], 1),
        largest_gap_degrees=round(largest[0], 1),
        elevation_spread_degrees=round(spread, 1),
    )
    one_sided = largest[0] > 180.0
    for width, start, end in sorted(gaps, key=lambda gap: -gap[0]):
        if width <= OPEN:
            continue
        if one_sided and start is largest[1]:
            continue  # the outside of a one-sided arc is handled as "extend" below
        count = max(1, round(width / STEP) - 1)
        for k in range(1, count + 1):
            azimuth = start["azimuth"] + width * k / (count + 1)
            elevation = start["elevation"] + (end["elevation"] - start["elevation"]) * k / (
                count + 1
            )
            shots.append(
                _shot(
                    "fill",
                    f"In the open side of {width:.0f}° between photo {start['index'] + 1} and photo "
                    f"{end['index'] + 1}: about {width * k / (count + 1):.0f}° from photo "
                    f"{start['index'] + 1}, same height.",
                    found,
                    azimuth,
                    elevation,
                    between=[start["index"], end["index"]],
                )
            )
    if one_sided:
        first, last = largest[2], largest[1]  # the arc starts after the gap and ends before it
        fits = int((largest[0] - STEP / 2) // STEP)  # shots that fit in the open outside
        for k in range(fits):
            steps = k // 2 + 1
            if k % 2 == 0:  # continue the walk past the last photo first, then go back
                shots.append(
                    _shot(
                        "extend",
                        f"Keep walking the same way past photo {last['index'] + 1}: about "
                        f"{steps * STEP:.0f}° further around the dish, same height.",
                        found,
                        last["azimuth"] + steps * STEP,
                        last["elevation"],
                        beside=last["index"],
                        offset_degrees=steps * STEP,
                    )
                )
            else:
                shots.append(
                    _shot(
                        "extend",
                        f"Go back past photo {first['index'] + 1}: about {steps * STEP:.0f}° "
                        "the other way around the dish, same height.",
                        found,
                        first["azimuth"] - steps * STEP,
                        first["elevation"],
                        beside=first["index"],
                        offset_degrees=-steps * STEP,
                    )
                )
    if spread < SAME_HEIGHT and (found["up"] == "ground" or 360.0 - largest[0] >= HEIGHT_SPAN):
        target = LOW if mean_elevation >= (LOW + HIGH) / 2 else HIGH
        word = "lower" if target < mean_elevation else "higher"
        purpose = "the sides of the food" if word == "lower" else "the top of the food"
        span = 360.0 - largest[0]
        ring = max(1, min(4, round(span / RING_STEP) + 1))
        for k in range(ring):
            azimuth = ordered[0]["azimuth"] + (span * k / (ring - 1) if ring > 1 else span / 2)
            near = min(ordered, key=lambda photo: abs(_diff(photo["azimuth"], azimuth)))
            shots.append(
                _shot(
                    "height",
                    f"{word.capitalize()} ring, beside photo {near['index'] + 1}: hold the phone "
                    f"about {target:.0f}° above the table (now about {mean_elevation:.0f}°) to "
                    f"show {purpose}.",
                    found,
                    azimuth,
                    target,
                    beside=near["index"],
                )
            )
    # Retakes first, then open sides (widest first), then the walk, then height.
    priority = {"retake": 0, "fill": 1, "extend": 2, "height": 3}
    shots.sort(key=lambda shot: priority[shot["kind"]])
    # Every shot, a retake too, adds one photo to a session of at most MAX_SESSION.
    room = max(0, min(MAX_SHOTS, MAX_SESSION - len(names)))
    trimmed = _balanced(shots, room)
    for number, shot in enumerate(trimmed):
        shot["label"] = chr(65 + number)
    complete = not unlinked and not weak and largest[0] <= OPEN and spread >= SAME_HEIGHT
    return summary | {
        "shots": [] if complete else trimmed,
        "more": 0 if complete else max(0, len(shots) - len(trimmed)),
        "status": "complete" if complete else ("full" if room == 0 else "continue"),
    }


def _balanced(shots: list[dict], limit: int = MAX_SHOTS) -> list[dict]:
    """At most ``limit`` shots, keeping retakes first and one height shot if any is planned."""
    if len(shots) <= limit:
        return shots
    heights = [shot for shot in shots if shot["kind"] == "height"]
    others = [shot for shot in shots if shot["kind"] != "height"]
    keep_height = 1 if heights and len(others) >= limit and limit > 1 else 0
    chosen = others[: limit - keep_height]
    chosen += heights[: limit - len(chosen)]
    return chosen


def _align(parent: dict, child: dict) -> tuple[float, float, float, int] | None:
    """Map parent azimuths into the child: child = sign * parent + offset. Returns the fit."""
    import numpy as np

    before = {photo["index"]: photo["azimuth"] for photo in parent["photos"]}
    after = {photo["index"]: photo["azimuth"] for photo in child["photos"]}
    shared = sorted(set(before) & set(after))
    if len(shared) < 2:
        return None
    best = None
    for sign in (1.0, -1.0):
        deltas = np.radians([after[i] - sign * before[i] for i in shared])
        offset = degrees(atan2(np.sin(deltas).mean(), np.cos(deltas).mean()))
        residual = float(np.mean([abs(_diff(after[i], sign * before[i] + offset)) for i in shared]))
        if best is None or residual < best[2]:
            best = (sign, offset, residual, len(shared))
    return best


def progress(parent: dict, child: dict) -> dict | None:
    """What photos added to the same session filled, compared with the earlier run's plan."""
    lineage = child.get("lineage") or {}
    if lineage.get("kind") != "added" or lineage.get("run") != parent.get("id"):
        return None
    before, after = plan(parent), plan(child)
    if before is None or after is None:
        return None
    earlier = int(lineage.get("earlier_photos", len(parent.get("photos") or [])))
    added = list(range(earlier, len(child.get("photos") or [])))
    child_geometry = after["geometry"]
    linked_added = (
        [p for p in child_geometry["photos"] if p["index"] in added] if child_geometry else []
    )
    solid_added = [p for p in linked_added if p["index"] not in after["weak"]]
    fit = (
        _align(before["geometry"], child_geometry)
        if before["geometry"] and child_geometry
        else None
    )
    shots = []
    for shot in before["shots"]:
        entry = {"kind": shot["kind"], "text": shot["text"], "filled_by": None}
        if shot["kind"] == "retake":
            # A retake is filled once that photo links well; the added photo made the bridge.
            photo = shot.get("photo")
            entry["filled_by"] = (
                "linked" if photo not in after["unlinked"] and photo not in after["weak"] else None
            )
        elif "azimuth" in shot and fit is not None:
            sign, offset, _, _ = fit
            target = _wrap(sign * shot["azimuth"] + offset)
            near = [
                photo
                for photo in solid_added
                if abs(_diff(photo["azimuth"], target)) <= FILLED
                and (shot["kind"] != "height" or abs(photo["elevation"] - shot["elevation"]) <= 10)
            ]
            if near:
                entry["filled_by"] = min(
                    near, key=lambda photo: abs(_diff(photo["azimuth"], target))
                )["index"]
        shots.append(entry)
    filled = sum(1 for shot in shots if shot["filled_by"] is not None)

    def numbers(found: dict, receipt: dict) -> dict:
        metrics = receipt.get("metrics") or {}
        return {
            "photos": found["total"],
            "linked": found["linked"],
            "distinct": found["distinct"],
            "span_degrees": found["span_degrees"],
            "largest_gap_degrees": found["largest_gap_degrees"],
            "elevation_spread_degrees": found["elevation_spread_degrees"],
            "points": metrics.get("points"),
            "reprojection_px": metrics.get("mean_reprojection_px"),
            "status": found["status"],
            "shots_planned": len(found["shots"]) + found["more"],
        }

    return {
        "method": METHOD,
        "added": len(added),
        "added_linked": len(linked_added),
        "added_weak": len(linked_added) - len(solid_added),
        "alignment": None
        if fit is None
        else {
            "mirrored": fit[0] < 0,
            "residual_degrees": round(fit[2], 2),
            "shared_photos": fit[3],
            "reliable": fit[2] <= ALIGN_LIMIT,
        },
        "shots": shots,
        "filled": filled,
        "before": numbers(before, parent),
        "after": numbers(after, child),
    }


def svg(found: dict, width: int = 320) -> str:
    """Top-down map: dish in the middle, linked photos as dots, planned shots as rings."""
    geometry_ = found.get("geometry")
    if not geometry_:
        return ""
    half = width / 2
    radius = half - 34
    parts = [
        f'<svg class="capture-map" viewBox="0 0 {width} {width}" role="img" '
        f'aria-label="Top view: {len(geometry_["photos"])} linked photos and '
        f'{len(found["shots"])} planned shots around the dish">',
        f'<circle cx="{half}" cy="{half}" r="{radius}" class="capture-map__orbit"/>',
        f'<circle cx="{half}" cy="{half}" r="{radius * 0.28:.1f}" class="capture-map__dish"/>',
    ]

    def point(azimuth: float, scale: float = 1.0) -> tuple[float, float]:
        # Photo 1 at the bottom (where the user stood first), positive = counter-clockwise.
        angle = radians(90.0 + azimuth)
        return half + radius * scale * cos(angle), half + radius * scale * sin(angle)

    for photo in geometry_["photos"]:
        x, y = point(photo["azimuth"])
        weak = " capture-map__photo--weak" if photo["index"] in found.get("weak", []) else ""
        parts.append(
            f'<g class="capture-map__photo{weak}"><circle cx="{x:.1f}" cy="{y:.1f}" r="9"/>'
            f'<text x="{x:.1f}" y="{y + 3.5:.1f}">{photo["index"] + 1}</text></g>'
        )
    for shot in found["shots"]:
        if "azimuth" not in shot:
            continue
        scale = 0.72 if shot["kind"] == "height" else 1.0
        x, y = point(shot["azimuth"], scale)
        parts.append(
            f'<g class="capture-map__shot capture-map__shot--{shot["kind"]}">'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11"/>'
            f'<text x="{x:.1f}" y="{y + 3.5:.1f}">{shot["label"]}</text></g>'
        )
    parts.append("</svg>")
    return "".join(parts)
