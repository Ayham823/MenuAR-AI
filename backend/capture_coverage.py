"""Which photos a run linked, and which side of the dish its registered views leave open.

Everything here is read from the engine summary that a run already saved: the registered
photo names, each camera centre and viewing direction, and how many 3D points each photo
sees. Nothing is reconstructed again. The angular coverage is a geometric heuristic in the
model's own arbitrary frame: it assumes the photos circle one dish at a similar height.
"""

from math import atan2, degrees

WEAK_SHARE = 0.3  # a photo seeing under 30 % of the median photo's points is weakly linked
STEP_DEGREES = 20  # suggested angular step between neighbouring photos
# Photos whose view of the dish differs by less than this are the same viewpoint (L15 sweep:
# video frames without camera motion linked "14/14" while giving only 7 distinct views).
SAME_VIEW_DEGREES = 0.5


def _center(cameras, np):
    """Least-squares point closest to every viewing ray: the dish the photos look at."""
    system, target = np.zeros((3, 3)), np.zeros(3)
    for camera in cameras:
        origin = np.array(camera["center"], float)
        ray = np.array(camera["direction"], float)
        ray /= np.linalg.norm(ray)
        projector = np.eye(3) - np.outer(ray, ray)
        system += projector
        target += projector @ origin
    return np.linalg.lstsq(system, target, rcond=None)[0]


def coverage(receipt: dict) -> dict | None:
    """Linked and unlinked photos, weak links and the largest uncovered angle, if recorded."""
    metrics = receipt.get("metrics") or {}
    cameras = metrics.get("cameras")
    photos = receipt.get("photos") or []
    if not cameras or not photos:
        return None
    linked = {camera["name"] for camera in cameras}
    names = [photo["name"] for photo in photos]
    result = {
        "total": len(names),
        "linked": [index for index, name in enumerate(names) if name in linked],
        "unlinked": [index for index, name in enumerate(names) if name not in linked],
        "weak": [],
        "span_degrees": None,
        "gap_degrees": None,
        "gap_after": None,
        "gap_before": None,
        "distinct": None,
        "repeated": [],
    }
    counts = sorted(camera.get("points", 0) for camera in cameras)
    median = counts[len(counts) // 2]
    result["weak"] = [
        names.index(camera["name"])
        for camera in cameras
        if camera["name"] in names and camera.get("points", 0) < WEAK_SHARE * median
    ]
    if len(cameras) < 3 or any("direction" not in camera for camera in cameras):
        return result
    import numpy as np

    center = _center(cameras, np)
    offsets = np.array([camera["center"] for camera in cameras], float) - center
    kept, repeated = [], []
    for offset, camera in sorted(
        zip(offsets, cameras, strict=True), key=lambda pair: names.index(pair[1]["name"])
    ):
        ray = offset / (np.linalg.norm(offset) or 1.0)
        if all(
            degrees(np.arccos(np.clip(ray @ other, -1, 1))) >= SAME_VIEW_DEGREES for other in kept
        ):
            kept.append(ray)
        else:
            repeated.append(names.index(camera["name"]))
    result.update(distinct=len(kept), repeated=repeated)
    # The orbit plane is spanned by the two largest directions of camera spread.
    _, _, axes = np.linalg.svd(offsets - offsets.mean(axis=0))
    first, second = axes[0], axes[1]
    angles = sorted(
        (degrees(atan2(offset @ second, offset @ first)) % 360, camera["name"])
        for offset, camera in zip(offsets, cameras, strict=True)
    )
    gaps = [
        ((angles[(i + 1) % len(angles)][0] - angle) % 360, i) for i, (angle, _) in enumerate(angles)
    ]
    gap, at = max(gaps)
    result.update(
        span_degrees=round(360 - gap),
        gap_degrees=round(gap),
        gap_after=names.index(angles[at][1]),
        gap_before=names.index(angles[(at + 1) % len(angles)][1]),
    )
    return result


def _photos(indices: list[int]) -> str:
    listed = ", ".join(str(index + 1) for index in indices)
    return f"Photo {listed}" if len(indices) == 1 else f"Photos {listed}"


def advice(found: dict | None) -> list[str]:
    """Short, plain reasons for the next photo, most important first."""
    if found is None:
        return []
    tips = []
    if found["unlinked"]:
        tips.append(
            f"{_photos(found['unlinked'])} could not be linked to the others. Add a photo between "
            "each one and its neighbours so most of the dish appears in both."
        )
    if found["weak"]:
        tips.append(
            f"{_photos(found['weak'])} shares few points with the model. Retake closer, sharper "
            "or with more overlap."
        )
    if found.get("repeated"):
        tips.append(
            f"{_photos(found['repeated'])} {'was' if len(found['repeated']) == 1 else 'were'} taken "
            f"from the same spot as an earlier photo (under {SAME_VIEW_DEGREES}° apart), so "
            f"only {found['distinct']} of the linked photos are distinct viewpoints. Move the "
            "camera between photos; from a video, take frames where the camera is moving."
        )
    gap, span = found.get("gap_degrees"), found.get("span_degrees")
    if gap is not None and gap > 180:
        tips.append(
            f"The linked views cover only about {span}° of one side of the dish. Walk around it and "
            f"add a photo about every {STEP_DEGREES}°, keeping the whole dish in frame."
        )
    elif gap is not None and gap > STEP_DEGREES * 1.5:
        needed = max(1, round(gap / STEP_DEGREES) - 1)
        tips.append(
            f"The linked views cover about {span}° around the dish. The largest open side is about "
            f"{gap}° wide, between photo {found['gap_after'] + 1} and photo "
            f"{found['gap_before'] + 1}. Add about {needed} photo{'s' if needed > 1 else ''} there."
        )
    if not tips:
        tips.append(
            "Every photo is linked and no large side is open. A higher or lower view can fill "
            "the top and the sides."
        )
    return tips
