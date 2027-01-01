"""Camera positions from the printed sheet as it really lies there: taped askew and curling.

``refine`` solves the lens and the true place of each marker from a session's own photos, starting
from the printed layout. ``locate`` then places one photo, from two markers on. Distances rest on the
printed 25 mm; until a person checks the print with a ruler no size is verified.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from capture import sheet

MIN_MARKERS = 2
MOST_SD = 6.0  # degrees; a position less sure than that guides nobody
FEW = 4  # markers; below that a pose is accepted only when the two readings of it clearly differ
START_PHOTOS = 4  # with positions; before that the printed layout is used
MOST_PHOTOS = 36  # spread over the session, for lens and layout
PAPER_MM = 4.0  # how far a marker usually lies from its printed place
LAYOUT_MISFIT_PX = 1.5  # of 1280 pixels; a solved layout that fits worse is not used
MISFIT_MM = {"measured": 1.5, "estimated": 8.0}
LENS, LENS_SD = 0.71, 0.05  # focal length as a share of the long side
NEAR = 25.0  # degrees between photos that the layout needs at least


@dataclass
class Layout:
    """Marker corners in sheet millimetres (4x3 each), as printed until solved from photos."""

    solved: frozenset[int] = frozenset()
    corners: dict[int, np.ndarray] = field(
        default_factory=lambda: {
            m: np.column_stack([sheet.corners(m), np.zeros(4)]) for m in sheet.CENTRES
        }
    )
    rms_px: float | None = None


@dataclass
class Place:
    R: np.ndarray
    t: np.ndarray
    markers: int
    rms_px: float
    misfit_mm: float
    knowledge: str
    angle_sd: float  # degrees, from the corner misfit


def first_camera(size) -> sheet.Camera:
    """A phone's main lens (24 to 26 mm equivalent) before anything is measured."""
    f = LENS * max(size)
    K = np.array([[f, 0, size[0] / 2], [0, f, size[1] / 2], [0, 0, 1.0]])
    return sheet.Camera(tuple(size), K, np.zeros(5))


def locate(found: dict, camera: sheet.Camera, layout: Layout) -> Place | str:
    """The camera of one photo, or a short reason why there is none.

    On the owner's pizza photos these positions agree with the cameras of the finished build to
    about 2 degrees, 7 at worst with four markers or more. That is agreement and not accuracy:
    nobody measured where the phone really was.
    """
    place = _locate(found, camera, layout)
    if isinstance(place, str) or place.markers <= FEW:
        return place
    # one marker that was read wrongly or has curled since must not pull the whole pose
    off = {
        m: float(np.sqrt(((_seen(place, camera, layout.corners[m]) - q) ** 2).sum(1).mean()))
        for m, q in found.items()
        if m in layout.corners
    }
    limit = max(3 * float(np.median(list(off.values()))), 1.0)
    kept = {m: found[m] for m, o in off.items() if o <= limit}
    if len(kept) == len(off) or len(kept) < FEW:
        return place
    again = _locate(kept, camera, layout)
    return place if isinstance(again, str) else again


def _seen(place, camera, points) -> np.ndarray:
    return sheet.project(camera, sheet.Pose(place.R, place.t, 0, 0), points)


def _locate(found: dict, camera: sheet.Camera, layout: Layout) -> Place | str:
    import cv2

    ids = sorted(m for m in found if m in layout.corners)
    if len(ids) < MIN_MARKERS:
        return "sheet_not_visible" if not ids else "too_few_markers"
    world = np.concatenate([layout.corners[m] for m in ids])
    image = np.concatenate([found[m] for m in ids])
    flat = world * [1, 1, 0]  # the two plane solutions come from the flat sheet
    _, turns, moves, errors = cv2.solvePnPGeneric(
        flat, image, camera.K, camera.dist, flags=cv2.SOLVEPNP_IPPE
    )
    options = []
    for rvec, tvec in zip(turns, moves, strict=True):
        rvec, tvec = cv2.solvePnPRefineLM(world, image, camera.K, camera.dist, rvec, tvec)
        seen = cv2.projectPoints(world, rvec, tvec, camera.K, camera.dist)[0].reshape(-1, 2)
        R, t = cv2.Rodrigues(rvec)[0], tvec.ravel()
        if (-R.T @ t)[2] > 0 and t[2] > 0:
            options.append((float(np.sqrt(((seen - image) ** 2).sum(1).mean())), R, t, rvec))
    if not options:
        return "below_the_table"
    options.sort(key=lambda o: o[0])
    rms, R, t, rvec = options[0]
    if len(options) > 1 and len(ids) < FEW:
        apart = np.degrees(np.arccos(np.clip((np.trace(options[1][1] @ R.T) - 1) / 2, -1, 1)))
        if apart > 3 and options[1][0] < 1.5 * rms + 0.3:
            return "two_readings"
    misfit = rms * float(np.linalg.norm(t)) / float(camera.K[0, 0])
    kind = "measured" if layout.solved.issuperset(ids) else "estimated"
    if misfit > MISFIT_MM[kind]:
        kind = "estimated"
    if misfit > MISFIT_MM[kind]:
        return "sheet_does_not_fit"
    jacobian = cv2.projectPoints(world, rvec, t, camera.K, camera.dist)[1][:, :6]
    try:  # corners of one marker move together, so four of them count as one reading
        spread = np.linalg.inv(jacobian.T @ jacobian) * (rms**2 / 2) * 4
        sd = float(np.degrees(np.sqrt(np.trace(spread[:3, :3]))))
    except np.linalg.LinAlgError:
        return "too_few_markers"
    if sd > MOST_SD or (len(ids) < 3 and not layout.solved.issuperset(ids)):
        return "too_few_markers"
    return Place(R, t, len(ids), rms, misfit, kind, sd)


def spread(names: list, most=MOST_PHOTOS) -> list:
    return [names[i] for i in np.linspace(0, len(names) - 1, min(len(names), most)).astype(int)]


def follow(plan: dict, solved: dict) -> dict:
    """Markers nobody solved yet lie as the rest of their page does, not as printed."""
    out = dict(plan)
    for left in (True, False):
        page = [m for m in plan if (sheet.CENTRES[m][0] < 0) == left]
        known = [m for m in page if m in solved]
        if len(known) < 3:
            continue
        a = np.stack([plan[m].mean(0) for m in known])
        b = np.stack([solved[m].mean(0) for m in known])
        b[:, 2] = np.median(b[:, 2])  # curled corners do not tilt the page
        u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
        turn = (u @ np.diag([1, 1, np.sign(np.linalg.det(u @ v))]) @ v).T
        for m in page:
            out[m] = (plan[m] - a.mean(0)) @ turn.T + b.mean(0)
    return out | solved


def refine(photos: dict, size, camera=None, layout=None) -> tuple[sheet.Camera, Layout] | None:
    """Lens and marker places from photos of one camera. None when they do not show enough."""
    import cv2
    from scipy.optimize import least_squares
    from scipy.sparse import lil_matrix

    camera, start = camera or first_camera(size), layout or Layout()
    placed = {}
    for name, found in photos.items():
        place = locate(found, camera, start)
        if isinstance(place, Place) and place.markers >= FEW:
            placed[name] = place
    if len(placed) < START_PHOTOS:
        return None
    names = spread(list(placed))
    axes = np.stack([placed[n].R[2] for n in names])
    if np.degrees(np.arccos(np.clip((axes @ axes.T).min(), -1, 1))) < NEAR:
        return None  # from one side alone lens and paper cannot be told apart
    plan = Layout().corners
    count = {}
    for n in names:
        for m in photos[n]:
            if m in plan:
                count[m] = count.get(m, 0) + 1
    ids = sorted(m for m, c in count.items() if c >= 2)
    column = {m: 2 + 6 * len(names) + 6 * i for i, m in enumerate(ids)}
    rows = [(i, m) for i, n in enumerate(names) for m in sorted(photos[n]) if m in column]
    middle = {m: plan[m].mean(0) for m in ids}
    f0, k0 = camera.K[0, 0], camera.dist[0]
    centre = camera.K[:2, 2]
    x0 = np.zeros(2 + 6 * len(names) + 6 * len(ids))
    x0[:2] = 1.0, k0
    for i, n in enumerate(names):
        x0[2 + 6 * i : 8 + 6 * i] = np.r_[cv2.Rodrigues(placed[n].R)[0].ravel(), placed[n].t / 100]
    picture = np.stack([photos[names[i]][m] for i, m in rows])
    at = np.array([i for i, _ in rows])
    where = np.array([ids.index(m) for _, m in rows])
    local = np.stack([plan[m] - middle[m] for m in ids])
    home = np.stack([middle[m] for m in ids])

    def turn(v):
        """Rotation matrices of many rotation vectors."""
        angle = np.linalg.norm(v, axis=1)[:, None, None] + 1e-12
        k = np.zeros((len(v), 3, 3))
        k[:, 0, 1], k[:, 0, 2], k[:, 1, 2] = -v[:, 2], v[:, 1], -v[:, 0]
        k[:, 1, 0], k[:, 2, 0], k[:, 2, 1] = v[:, 2], -v[:, 1], v[:, 0]
        k /= angle
        return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k

    def world(x):
        own = x[2 + 6 * len(names) :].reshape(-1, 6)
        return local @ turn(own[:, :3]).transpose(0, 2, 1) + (home + own[:, 3:])[:, None]

    def misses(x):
        cams = x[2 : 2 + 6 * len(names)].reshape(-1, 6)
        points = world(x)[where] @ turn(cams[:, :3])[at].transpose(0, 2, 1)
        points = points + 100 * cams[at, None, 3:]
        flat = points[..., :2] / np.maximum(points[..., 2:], 1e-3)
        flat = flat * (1 + x[1] * (flat**2).sum(-1, keepdims=True))
        return f0 * x[0] * flat + centre - picture

    def errors(x):
        own = x[2 + 6 * len(names) :].reshape(-1, 6)
        return np.r_[
            misses(x).ravel(),
            (own[:, :3] / np.radians(6)).ravel(),
            (own[:, 3:] / PAPER_MM).ravel(),
            x[1] / 0.1,
            (x[0] * f0 / max(size) / LENS - 1) / LENS_SD,
        ]

    pattern = lil_matrix((8 * len(rows) + 6 * len(ids) + 2, len(x0)), dtype=int)
    for r, (i, m) in enumerate(rows):
        block = slice(8 * r, 8 * r + 8)
        pattern[block, :2] = 1
        pattern[block, 2 + 6 * i : 8 + 6 * i] = 1
        pattern[block, column[m] : column[m] + 6] = 1
    base = 8 * len(rows)
    for i in range(len(ids)):
        for k in range(6):
            pattern[base + (3 * i + k if k < 3 else 3 * (len(ids) + i) + k - 3),
                    2 + 6 * len(names) + 6 * i + k] = 1  # fmt: skip
    pattern[-2, 1] = pattern[-1, 0] = 1
    found = least_squares(
        errors, x0, jac_sparsity=pattern, loss="soft_l1", x_scale="jac", max_nfev=40, ftol=1e-5
    )
    x = found.x
    off = np.sqrt((misses(x) ** 2).sum(-1).mean(-1))
    rms = float(np.sqrt(np.median(off**2)))
    if not 0.5 < x[0] * f0 / max(size) < 2 or rms > LAYOUT_MISFIT_PX * max(size) / 1280:
        return None
    K = camera.K.copy()
    K[0, 0] = K[1, 1] = f0 * x[0]
    solved = Layout(frozenset(ids), follow(plan, dict(zip(ids, world(x), strict=True))), rms)
    return sheet.Camera(tuple(size), K, np.array([x[1], 0, 0, 0, 0])), solved
