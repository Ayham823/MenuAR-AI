"""Synthetic photos of the measurement sheet with exactly known cameras (authored fixture)."""

from functools import lru_cache

import numpy as np

from capture import sheet

JOIN = (1.4, -0.8, 0.3)  # millimetres and degrees between the two taped pages
PX = 6  # texture pixels per millimetre


def texture(join=(0.0, 0.0, 0.0), scale=(1.0, 1.0)) -> np.ndarray:
    """The printed sheet as a person may tape and print it: right page moved, both scaled."""
    import cv2

    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, sheet.DICTIONARY))
    page = np.full((int(sheet.HEIGHT * PX), int(sheet.WIDTH * PX)), 245, np.uint8)
    a = np.radians(join[2])
    spin = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    for marker, (x, _) in sheet.CENTRES.items():
        xy = sheet.corners(marker) * scale
        if x > 0:
            xy = xy @ spin.T + join[:2]
        _paint(page, dictionary, marker, xy, PX)
    return page


def _paint(page, dictionary, marker, xy, px):
    import cv2

    art = np.where(cv2.aruco.generateImageMarker(dictionary, marker, 150) > 0, 245, 20)
    corner = np.array([[0, 0], [150, 0], [150, 150], [0, 150]], np.float32) - 0.5
    target = np.column_stack(
        [(xy[:, 0] + page.shape[1] / px / 2) * px, (page.shape[0] / px / 2 - xy[:, 1]) * px]
    )
    H = cv2.getPerspectiveTransform(corner, (target - 0.5).astype(np.float32))
    size = page.shape[::-1]
    sharp = {"flags": cv2.INTER_NEAREST, "borderMode": cv2.BORDER_CONSTANT}
    inside = cv2.warpPerspective(np.ones((150, 150), np.uint8), H, size, **sharp) > 0
    page[inside] = cv2.warpPerspective(art.astype(np.uint8), H, size, **sharp)[inside]


def look(azimuth, elevation, distance, target=(0.0, 0.0, 15.0), roll=0.0):
    a, e, r = np.radians([azimuth, elevation, roll])
    target = np.asarray(target, float)
    centre = target + distance * np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    forward = (target - centre) / distance
    right = np.cross(forward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    R = np.stack([right, np.cross(forward, right), forward])
    turn = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    R = turn @ R
    return R, -R @ centre


def camera(width=1600, height=1200, focal=1250.0, k1=0.04, k2=-0.05) -> sheet.Camera:
    K = np.array([[focal, 0, width / 2 + 9], [0, focal, height / 2 - 6], [0, 0, 1.0]])
    return sheet.Camera((width, height), K, np.array([k1, k2, 0, 0, 0.0]))


_RAYS: dict = {}


def _rays(cam) -> np.ndarray:
    import cv2

    key = (cam.size, cam.K.tobytes(), cam.dist.tobytes())
    if key not in _RAYS:
        w, h = cam.size
        u, v = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        pixels = np.stack([u, v], -1).reshape(-1, 1, 2)
        flat = cv2.undistortPoints(pixels, cam.K, cam.dist).reshape(-1, 2)
        _RAYS[key] = np.column_stack([flat, np.ones(len(flat), np.float32)])
    return _RAYS[key]


def photo(page, cam, R, t, *, food=55.0, box=None, blur=0.0, seed=0):
    """Grey photo of the sheet, with a food cylinder or a box that carries the check marker."""
    import cv2

    w, h = cam.size
    rays = _rays(cam) @ R
    centre = -R.T @ t

    def layer(image, z, px, border):
        s = (z - centre[2]) / rays[:, 2]
        x, y = (centre + rays * s[:, None])[:, :2].T
        mx = ((x + image.shape[1] / px / 2) * px - 0.5).reshape(h, w).astype(np.float32)
        my = ((image.shape[0] / px / 2 - y) * px - 0.5).reshape(h, w).astype(np.float32)
        return cv2.remap(image, mx, my, cv2.INTER_AREA, borderValue=border)

    out = layer(page, 0.0, PX, 90).astype(np.float32)
    pose = sheet.Pose(R, t, 0, 0)
    if food:
        ring = np.linspace(0, 2 * np.pi, 60, endpoint=False)
        for radius, low, high, tone in ((100, 0, 18, 225), (55, 18, 18 + food, 130)):
            xy = radius * np.column_stack([np.cos(ring), np.sin(ring)])
            solid = np.vstack([np.column_stack([xy, np.full(60, z)]) for z in (low, high)])
            hull = cv2.convexHull(sheet.project(cam, pose, solid).astype(np.float32))
            cv2.fillConvexPoly(out, np.round(hull).astype(np.int32), tone)
    if box:
        side, top = box
        half = side / 2 + 12
        base = np.array([[-half, -half], [half, -half], [half, half], [-half, half]])
        solid = np.vstack([np.column_stack([base, np.full(4, z)]) for z in (0, top)])
        hull = cv2.convexHull(sheet.project(cam, pose, solid).astype(np.float32))
        cv2.fillConvexPoly(out, np.round(hull).astype(np.int32), 110)
        lid = np.full((int(2 * half * 10),) * 2, 245, np.uint8)
        dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, sheet.DICTIONARY))
        h2 = side / 2
        _paint(lid, dictionary, 0, np.array([[-h2, h2], [h2, h2], [h2, -h2], [-h2, -h2]]), 10)
        lid = np.clip(lid, 1, 255)
        top_layer = layer(lid, top, 10, 0)
        mask = layer(np.full_like(lid, 255), top, 10, 0) > 250
        out[mask] = top_layer[mask]
    out = cv2.GaussianBlur(out, (0, 0), 0.7 + blur)
    out += np.random.default_rng(seed).normal(0, 2.0, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8)


def orbit(stations=range(12), rings=((33.0, 470.0), (60.0, 510.0)), jitter=0.0):
    """(ring, number, R, t) for a walk around the sheet."""
    rng = np.random.default_rng(3)
    for ring, (elevation, distance) in enumerate(rings):
        for i in stations:
            d = rng.uniform(-jitter, jitter, 3)
            yield (
                ring,
                i + 1,
                *look(
                    sheet.station_azimuth(i + 1) + d[0],
                    elevation + d[1] / 2,
                    distance + 4 * d[2],
                    roll=d[0] / 2,
                ),
            )


@lru_cache(1)
def dish_photos() -> tuple[sheet.Camera, np.ndarray, dict, dict]:
    """The 24 photos of a good session: camera, printed page, true poses and images."""
    cam, page, truth, images = camera(), texture(JOIN), {}, {}
    for ring, number, R, t in orbit(jitter=5):
        name = f"{ring}-{number:02}.jpg"
        truth[name], images[name] = (R, t), photo(page, cam, R, t, seed=number)
    return cam, page, truth, images
