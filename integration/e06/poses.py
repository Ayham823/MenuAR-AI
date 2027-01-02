"""Camera poses of product photos. A pose is measured or reconstructed, never assumed.

``measured``       the printed sheet ``menuar-sheet-v1`` lies under the plate (``capture.sheet``)
``reconstructed``  ``trace.npz`` of a finished build
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import frames  # noqa: E402
import track  # noqa: E402

from capture import sheet  # noqa: E402

LENS_PHOTOS = 24  # a walk has up to 100 photos; these many, spread over it, give the lens
FULL_LENS = 6  # photos; from here on the lens distortion is solved too
MISFIT_MM = {"photos": 0.5, "first_photos": 1.5}  # of the marker corners on the sheet
FOCAL_SD = 0.02  # of the focal length
FLAT_SHARE = 0.9  # of the photos; if fewer fit the flat sheet, its real shape is solved
MIN_TILT = 12.0  # degrees between photos and the sheet's normal that show the focal length


def gray(jpeg: bytes) -> np.ndarray:
    import cv2

    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("Unreadable photo")
    return image


def first_lens(seen: dict, size) -> sheet.Camera | None:
    """One focal length and nothing else, for the first photos of a session."""
    import cv2

    boards, corners = [], []
    for found in seen.values():
        ids = sorted(m for m in found if m in sheet.CENTRES)
        if len(ids) >= sheet.MIN_MARKERS:
            boards.append(sheet._board(ids, sheet.PrintScale(), (0, 0, 0)).astype(np.float32))
            corners.append(np.concatenate([found[m] for m in ids]).astype(np.float32))
    if not boards:
        return None
    w, h = size
    K = np.array([[0.8 * max(size), 0, w / 2], [0, 0.8 * max(size), h / 2], [0, 0, 1.0]])
    flags = (
        cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_FIX_PRINCIPAL_POINT
        | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K1 | cv2.CALIB_FIX_K2 | cv2.CALIB_FIX_K3
    )  # fmt: skip
    _, K, dist, turns, _, sd, _, _ = cv2.calibrateCameraExtended(
        boards, corners, size, K, np.zeros(5), flags=flags
    )
    tilt = max(np.degrees(np.arccos(min(1, abs(cv2.Rodrigues(r)[0][2, 2])))) for r in turns)
    if not 0.3 * max(size) < K[0, 0] < 4 * max(size) or tilt < MIN_TILT:
        return None
    if sd.ravel()[1] > FOCAL_SD * K[0, 0]:
        return None
    return sheet.Camera(tuple(size), K, dist.ravel()[:5])


def solve(
    photos: dict[str, dict], sizes: dict[str, tuple], lenses=None, known=None
) -> dict[str, dict]:
    """Marker corners of each photo to a station or a reason, photos of one size together.

    A flat, well-taped sheet is used as printed. Otherwise ``track`` solves how it really lies.
    ``lenses`` receives, for each photo size, the camera, the layout and how they were found.
    With ``known``, an earlier entry of it, a sheet that is not flat is not solved again, which can
    take seconds: the earlier lens places the photos, and ``lenses`` stays without an entry.
    """
    out = {}
    for size in set(sizes.values()):
        group = {n: photos[n] for n in photos if sizes[n] == size}
        shown = {
            n: f
            for n, f in group.items()
            if sum(m in sheet.CENTRES for m in f) >= sheet.MIN_MARKERS
        }
        out |= {
            n: dict(knowledge="unknown", reason="sheet_not_visible")
            for n in group
            if n not in shown
        }
        visible = [n for n, f in group.items() if sum(m in sheet.CENTRES for m in f) >= 2]
        solution, lens = None, "photos"
        if len(shown) >= FULL_LENS:
            some = np.linspace(0, len(shown) - 1, min(len(shown), LENS_PHOTOS)).astype(int)
            names = list(shown)
            solution = sheet.solve({names[i]: shown[names[i]] for i in some}, size)
            if solution and (solution.focal_sd or 0) > FOCAL_SD * solution.camera.K[0, 0]:
                solution = None
            elif solution and len(shown) > len(some):
                solution = sheet.solve(shown, size, solution.camera)
        if solution is None and shown:
            lens = "first_photos"
            camera = first_lens(shown, size)
            solution = camera and sheet.solve(shown, size, camera)
        flat = {}
        for name in shown:
            pose = solution and solution.poses.get(name)
            if not pose:
                flat[name] = dict(knowledge="unknown", reason="lens_not_known")
                continue
            misfit = pose.rms_px * pose.distance / float(solution.camera.K[0, 0])
            place = frames.station(pose.R, pose.t)
            if misfit > MISFIT_MM[lens] or place is None:
                flat[name] = dict(knowledge="unknown", reason="sheet_does_not_fit")
                continue
            flat[name] = dict(
                knowledge="measured",
                method=sheet.VERSION,
                lens=lens,
                station=place,
                markers=pose.markers,
                misfitMm=round(misfit, 3),
                misfitPx=round(pose.rms_px, 3),
            )
        fits = [n for n, p in flat.items() if p["knowledge"] == "measured"]
        if visible and len(fits) < FLAT_SHARE * len(visible):
            if known:
                flat = bent(group, size, None, None, known)
            else:
                flat = bent(group, size, solution.camera if fits else None, lenses)
        elif fits and lenses is not None:
            lenses[size] = solution.camera, track.Layout(), lens == "photos"
        out |= flat
    return out


def bent(group: dict, size, camera, lenses, known=None) -> dict[str, dict]:
    """The same for a sheet that is taped askew, curls or is half hidden.

    ``known`` is an earlier entry of ``lenses``. It is used as it is, which is fast.
    """
    got = known[:2] if known else track.refine(group, size, camera)
    camera, layout = got or (camera or track.first_camera(size), track.Layout())
    out, places = {}, {}
    for name, found in group.items():
        place = track.locate(found, camera, layout)
        seat = None if isinstance(place, str) else frames.station(place.R, place.t)
        if seat is None:
            reason = place if isinstance(place, str) else "below_the_table"
            out[name] = dict(knowledge="unknown", reason=reason)
            continue
        places[name] = place
        out[name] = dict(
            knowledge=place.knowledge,
            method="menuar-sheet-v1-as-it-lies",
            lens="photos" if got else "typical_phone",
            station=seat,
            markers=place.markers,
            misfitMm=round(place.misfit_mm, 3),
            misfitPx=round(place.rms_px, 3),
            angleSdDeg=round(place.angle_sd, 2),
        )
    # from one side only, lens and distance are not yet settled
    seats = [p["station"].az for p in out.values() if "station" in p]
    round_trip = known[2] if known else got is not None and around(seats)
    if lenses is not None and places:
        lenses[size] = camera, layout, round_trip
    for name in places:
        if not round_trip:
            out[name]["knowledge"] = "estimated"
    return out


def around(azimuths: list[float]) -> bool:
    """Photos from more than half a circle: their largest gap is below 180 degrees."""
    a = np.sort(np.asarray(azimuths, float))
    return len(a) > 2 and float(np.max(np.diff(np.r_[a, a[0] + 360]))) < 180


def measured(jpegs: dict[str, bytes]) -> dict[str, dict]:
    images = {n: gray(j) for n, j in jpegs.items()}
    return solve(
        {n: sheet.detect(i) for n, i in images.items()},
        {n: i.shape[::-1] for n, i in images.items()},
    )


def reconstructed(trace: Path) -> dict[str, dict]:
    """Cameras of a finished build. The unit is the display size of the model, not millimetres."""
    out = {}
    with np.load(trace, allow_pickle=False) as data:
        for i, name in enumerate(data["names"]):
            cam = data[f"camera{i}"]
            R, t = frames.from_display(data["display_to_world"], cam[:, 3:6], cam[:, 6])
            place = frames.station(R, t, unit="display")
            out[str(name)] = (
                dict(knowledge="reconstructed", method="engine-trace", station=place)
                if place
                else dict(knowledge="unknown", reason="below_the_object")
            )
    return out
