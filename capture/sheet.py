"""Printed measurement sheet: layout, detection and camera poses (``menuar-sheet-v1``).

One A3 sheet, or two A4 pages taped together, lies under the plate. Its 25 mm ArUco markers come
from the dictionary that ``ai.surface.scale_from_marker`` reads, so the same photos also give
real size with ``scripts.surface build --marker-mm 25``. Id 0 is left for the separate check
marker of the known-object test.

Sheet frame: millimetres, origin at the centre, x right, y towards the top of the page, z up.
Pixels are those stored in the file; the EXIF rotation is not applied, so one camera keeps one
pixel grid in portrait and landscape.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

VERSION = "menuar-sheet-v1"
DICTIONARY = "DICT_4X4_50"
WIDTH, HEIGHT = 420.0, 297.0
MARKER_MM = 25.0
CHECK_ID, CHECK_MM = 0, 50.0
CENTRE_ID = 49  # the plate must hide it
PLATE_MM = 210.0
STATIONS = 12
# outer edges of the black squares on each page, the distances a person checks with a ruler
PRINT_WIDTH_MM, PRINT_HEIGHT_MM = 195.0, 282.0
MIN_MARKERS = 6


def _centres() -> dict[int, tuple[float, float]]:
    columns = [s * x for s in (-1, 1) for x in (20.0, 54.0, 88.0, 122.0, 156.0, 190.0)]
    rows = [-128.5 + i * 257.0 / 7 for i in range(8)]
    places = [(x, y) for y in rows for x in sorted(columns)]
    kept = [(x, y) for x, y in places if abs(y) > 128 or abs(x) > 150]
    return {i + 1: place for i, place in enumerate(kept)} | {CENTRE_ID: (25.0, 0.0)}


CENTRES = _centres()


def corners(marker: int) -> np.ndarray:
    """Printed corners in the order ArUco reports them: top left, then clockwise."""
    x, y = CENTRES[marker]
    h = MARKER_MM / 2
    return np.array([[x - h, y + h], [x + h, y + h], [x + h, y - h], [x - h, y - h]])


def station_azimuth(number: int) -> float:
    """Number 1 is at the bottom edge; numbers grow anticlockwise."""
    return (-90.0 + (number - 1) * 360.0 / STATIONS) % 360


def nearest_station(azimuth: float) -> int:
    return int(round((azimuth + 90.0) % 360 / (360.0 / STATIONS))) % STATIONS + 1


@dataclass
class PrintScale:
    """Measured size divided by nominal size, for each page (left, right) and direction."""

    left: tuple[float, float] = (1.0, 1.0)
    right: tuple[float, float] = (1.0, 1.0)


@dataclass
class Camera:
    size: tuple[int, int]  # width, height in stored pixels
    K: np.ndarray
    dist: np.ndarray  # OpenCV k1 k2 p1 p2 k3

    def as_dict(self) -> dict:
        return {
            "width": self.size[0],
            "height": self.size[1],
            "fx": float(self.K[0, 0]),
            "fy": float(self.K[1, 1]),
            "cx": float(self.K[0, 2]),
            "cy": float(self.K[1, 2]),
            "distortion": [float(v) for v in np.ravel(self.dist)],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Camera:
        K = np.array([[data["fx"], 0, data["cx"]], [0, data["fy"], data["cy"]], [0, 0, 1.0]])
        return cls((data["width"], data["height"]), K, np.array(data["distortion"], float))


@dataclass
class Pose:
    R: np.ndarray  # sheet -> camera
    t: np.ndarray  # millimetres
    rms_px: float
    markers: int

    @property
    def centre(self) -> np.ndarray:
        return -self.R.T @ self.t

    @property
    def azimuth(self) -> float:
        return float(np.degrees(np.arctan2(self.centre[1], self.centre[0])) % 360)

    @property
    def elevation(self) -> float:
        c = self.centre
        return float(np.degrees(np.arctan2(c[2], np.hypot(c[0], c[1]))))

    @property
    def distance(self) -> float:
        return float(np.linalg.norm(self.centre))


@dataclass
class Solution:
    camera: Camera
    poses: dict[str, Pose]
    rms_px: float
    join: tuple[float, float, float]  # right page against left: dx mm, dy mm, turn in degrees
    focal_sd: float | None = None
    unsolved: list[str] = field(default_factory=list)


def detect(gray: np.ndarray) -> dict[int, np.ndarray]:
    """Marker id -> 4x2 pixel corners. Every id that is not where the sheet says is dropped."""
    import cv2

    from ai.surface import marker_detector

    quads, ids, _ = marker_detector(DICTIONARY).detectMarkers(gray)
    if ids is None:
        return {}
    found: dict[int, np.ndarray] = {}
    repeated = set()
    for marker, quad in zip(ids.ravel().tolist(), quads, strict=True):
        if marker in found:
            repeated.add(marker)
        found[marker] = quad.reshape(4, 2).astype(np.float64)
    for marker in repeated:
        del found[marker]
    on_sheet = [m for m in found if m in CENTRES]
    if len(on_sheet) < 2:
        return {m: found[m] for m in found if m == CHECK_ID}
    image = np.concatenate([found[m] for m in on_sheet])
    plane = np.concatenate([corners(m) for m in on_sheet])
    # 8 mm: far more than lens distortion or a badly taped join, far less than a wrong marker
    H, _ = cv2.findHomography(image, plane, cv2.RANSAC, 8.0)
    if H is None:
        return {}
    back = cv2.perspectiveTransform(image[None], H)[0]
    error = np.linalg.norm(back - plane, axis=1).reshape(-1, 4).max(axis=1)
    good = {m for m, e in zip(on_sheet, error, strict=True) if e < 8.0}
    return {m: q for m, q in found.items() if m in good or m == CHECK_ID}


def _board(markers, scale: PrintScale, join) -> np.ndarray:
    """Real positions (Nx3) of the marker corners, from ruler readings and the page join."""
    dx, dy, turn = join
    a = np.radians(turn)
    spin = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    parts = []
    for marker in markers:
        xy = corners(marker)
        if CENTRES[marker][0] < 0:
            xy = xy * scale.left
        else:
            xy = xy * scale.right @ spin.T + [dx, dy]
        parts.append(np.column_stack([xy, np.zeros(4)]))
    return np.concatenate(parts)


def _pose(camera: Camera, board, image) -> tuple[np.ndarray, np.ndarray, float] | None:
    import cv2

    ok, rvec, tvec = cv2.solvePnP(board, image, camera.K, camera.dist, flags=cv2.SOLVEPNP_IPPE)
    if not ok:
        return None
    rvec, tvec = cv2.solvePnPRefineLM(board, image, camera.K, camera.dist, rvec, tvec)
    seen, _ = cv2.projectPoints(board, rvec, tvec, camera.K, camera.dist)
    rms = float(np.sqrt(((seen.reshape(-1, 2) - image) ** 2).sum(axis=1).mean()))
    return cv2.Rodrigues(rvec)[0], tvec.ravel(), rms


def _rigid(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a, b = source - source.mean(axis=0), target - target.mean(axis=0)
    turn = np.arctan2((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(), (a * b).sum())
    R = np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
    return R, target.mean(axis=0) - R @ source.mean(axis=0)


def _on_plane(camera: Camera, R, t, image) -> np.ndarray:
    """Sheet-plane points (mm) where the rays of these pixels meet z = 0."""
    import cv2

    rays = cv2.undistortPoints(image.reshape(-1, 1, 2), camera.K, camera.dist).reshape(-1, 2)
    rays = np.column_stack([rays, np.ones(len(rays))]) @ R
    centre = -R.T @ t
    return (centre - rays * (centre[2] / rays[:, 2])[:, None])[:, :2]


def solve(
    seen: dict[str, dict[int, np.ndarray]],
    size: tuple[int, int],
    camera: Camera | None = None,
    scale: PrintScale | None = None,
) -> Solution | None:
    """Camera, poses and page join from the markers of several photos of one camera.

    Without ``camera`` the lens is calibrated from the same photos: one focal length, the
    principal point and two radial terms. None when fewer than 4 photos show enough markers.
    """
    import cv2

    scale = scale or PrintScale()
    names = [n for n, found in seen.items() if sum(m in CENTRES for m in found) >= MIN_MARKERS]
    unsolved = [n for n in seen if n not in names]
    if len(names) < (1 if camera else 4):
        return None
    ids = {n: sorted(m for m in seen[n] if m in CENTRES) for n in names}
    image = {n: np.concatenate([seen[n][m] for m in ids[n]]) for n in names}
    left = {n: np.repeat([CENTRES[m][0] < 0 for m in ids[n]], 4) for n in names}
    join = (0.0, 0.0, 0.0)
    fixed, focal_sd = camera, None
    for _ in range(12):
        board = {n: _board(ids[n], scale, join) for n in names}
        if fixed is None:
            if camera is None:
                f = 0.8 * max(size)
                start = np.array([[f, 0, size[0] / 2], [0, f, size[1] / 2], [0, 0, 1.0]])
                camera = Camera(size, start, np.zeros(5))
            flags = (
                cv2.CALIB_USE_INTRINSIC_GUESS
                | cv2.CALIB_FIX_ASPECT_RATIO
                | cv2.CALIB_ZERO_TANGENT_DIST
                | cv2.CALIB_FIX_K3
            )
            _, K, dist, _, _, sd, _, _ = cv2.calibrateCameraExtended(
                [board[n].astype(np.float32) for n in names],
                [image[n].astype(np.float32) for n in names],
                size,
                camera.K.copy(),
                camera.dist.copy(),
                flags=flags,
            )
            camera = Camera(size, K, dist.ravel()[:5])
            focal_sd = float(sd.ravel()[1])
        poses = {n: _pose(camera, board[n], image[n]) for n in names}
        printed, measured = [], []
        for n in names:
            if poses[n] is None or left[n].sum() < 8 or (~left[n]).sum() < 8:
                continue
            plane = _on_plane(camera, *poses[n][:2], image[n])
            nominal = _board(ids[n], scale, (0.0, 0.0, 0.0))[:, :2]
            R, t = _rigid(nominal[left[n]], plane[left[n]])
            printed.append(nominal[~left[n]])
            measured.append((plane[~left[n]] - t) @ R)
        if not printed:
            break
        R, t = _rigid(np.concatenate(printed), np.concatenate(measured))
        new = (float(t[0]), float(t[1]), float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))))
        moved = max(abs(a - b) for a, b in zip(new, join, strict=True))
        join = new
        if moved < 0.005:
            break
    solved = {
        n: Pose(poses[n][0], poses[n][1], poses[n][2], len(ids[n])) for n in names if poses[n]
    }
    if not solved:
        return None
    rms = float(np.sqrt(np.mean([p.rms_px**2 for p in solved.values()])))
    unsolved += [n for n in names if n not in solved]
    return Solution(camera, solved, rms, join, focal_sd, unsolved)


def project(camera: Camera, pose: Pose, points: np.ndarray) -> np.ndarray:
    import cv2

    rvec = cv2.Rodrigues(pose.R)[0]
    out, _ = cv2.projectPoints(np.asarray(points, float), rvec, pose.t, camera.K, camera.dist)
    return out.reshape(-1, 2)


def edge_quality(gray: np.ndarray, found: dict[int, np.ndarray]) -> dict | None:
    """Blur (20 to 80 % edge width in pixels) and paper/ink brightness from the marker edges.

    The two edge directions are measured apart and the worse one counts, so that motion blur
    along one direction is not averaged away.
    """
    import cv2

    widths: tuple[list, list] = ([], [])
    white, black = [], []
    unit = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    reach = 0.15  # of the marker side; the black border is 1/6 of it
    steps = np.linspace(-reach, reach, 61)
    for marker, quad in found.items():
        if marker not in CENTRES:
            continue
        H = cv2.getPerspectiveTransform(unit, quad.astype(np.float32))
        for edge in range(4):
            for along in (0.3, 0.5, 0.7):
                line = {
                    0: np.column_stack([np.full(61, along), steps]),
                    1: np.column_stack([1 - steps, np.full(61, along)]),
                    2: np.column_stack([np.full(61, along), 1 - steps]),
                    3: np.column_stack([steps, np.full(61, along)]),
                }[edge]
                at = cv2.perspectiveTransform(line[None].astype(np.float32), H)[0]
                values = cv2.remap(
                    gray, at[None, :, 0], at[None, :, 1], cv2.INTER_LINEAR, borderValue=0
                )[0].astype(float)
                outer, inner = np.median(values[:12]), np.median(values[-12:])
                if outer - inner < 25:
                    continue
                white.append(outer)
                black.append(inner)
                level = (values - inner) / (outer - inner)
                high = np.flatnonzero(level >= 0.8).max(initial=0)
                low = np.flatnonzero(level <= 0.2)
                low = low[low > high].min(initial=60)
                pixels = np.linalg.norm(at[-1] - at[0]) / 60
                widths[edge % 2].append((low - high) * pixels)
    if min(len(widths[0]), len(widths[1])) < 4:
        return None
    return {
        "blur_px": float(max(np.median(widths[0]), np.median(widths[1]))),
        "paper": float(np.median(white)),
        "ink": float(np.median(black)),
    }


def check_marker(solution: Solution, seen: dict[str, dict[int, np.ndarray]]) -> dict | None:
    """Side and height above the sheet of the check marker (id 0) lying on a known object."""
    import cv2

    from ai.surface import View, triangulate

    camera = solution.camera
    rays: list[list] = [[], [], [], []]
    for name, pose in solution.poses.items():
        quad = seen[name].get(CHECK_ID)
        if quad is None:
            continue
        flat = cv2.undistortPoints(quad.reshape(-1, 1, 2), camera.K, camera.dist).reshape(-1, 2)
        view = View(name, None, np.eye(3), pose.R, pose.t)
        for corner in range(4):
            rays[corner].append((view, flat[corner]))
    if len(rays[0]) < 2:
        return None
    points = np.array([triangulate(r) for r in rays])
    sides = np.linalg.norm(points - np.roll(points, -1, axis=0), axis=1)
    return {
        "photos": len(rays[0]),
        "side_mm": float(sides.mean()),
        "side_spread_mm": float(np.ptp(sides)),
        "height_mm": float(points[:, 2].mean()),
        "height_spread_mm": float(np.ptp(points[:, 2])),
    }
