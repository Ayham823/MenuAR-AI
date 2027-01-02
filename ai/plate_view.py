"""The round plate under the food, from photos whose place above the sheet is known (``plate-view-v1``)."""

from __future__ import annotations

import numpy as np

from ai.food_view import INNER_MM, Seen

VERSION = "plate-view-v1"
LOWEST = 3.0  # mm above the paper; the printed circle lies at 0
SIDES = ((-1, -1), (1, -1), (1, 1), (-1, 1))


def find(photos: list[tuple[np.ndarray, Seen]]) -> dict:
    """The rim of a round plate: one circle parallel to the sheet whose edge shows in the photos.

    ``photos`` are ``(bgr, Seen)``. The edges of all photos are laid over each other as seen from
    above, once for every height: only at the right one do they meet in a sharp circle. The outermost
    clear circle wins, as a plate often has more rings inside. A circle on the paper itself is no
    plate: the sheet has a printed one.
    """
    import cv2
    from scipy.optimize import minimize

    if len(photos) < 3:
        return {"knowledge": "unknown", "reason": "too_few_photos"}
    photos = [photos[i] for i in np.linspace(0, len(photos) - 1, min(8, len(photos))).astype(int)]
    turn = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    round_ = np.c_[np.cos(turn), np.sin(turn)]
    ready = []
    for bgr, seen in photos:
        grey = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        near = (
            cv2.dilate(
                seen.mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
            )
            > 0
        )  # no edge of the food counts
        # the printed markers have the strongest edges of all, so only the paper between them counts
        corners = np.array([[i * INNER_MM[0], j * INNER_MM[1], 0] for i, j in SIDES], float)
        rim = cv2.projectPoints(corners, cv2.Rodrigues(seen.R)[0], seen.t, seen.K, seen.dist)[0]
        inner = np.zeros(grey.shape, np.uint8)
        cv2.fillConvexPoly(inner, np.round(np.clip(rim, -2e4, 2e4)).astype(np.int32), 1)
        near |= inner == 0
        ready.append((cv2.GaussianBlur(grey, (0, 0), 2), near, seen, cv2.Rodrigues(seen.R)[0]))

    def edge(x, y, radius, height):
        """``(contrast, share of the circle with an edge)``, averaged over the photos."""
        rows = []
        for grey, near, seen, turned in ready:
            sides = []
            for off in (-1.5, 1.5):
                ring = np.c_[[x, y] + round_ * (radius + off), np.full(len(turn), height)]
                uv = cv2.projectPoints(ring, turned, seen.t, seen.K, seen.dist)[0][:, 0]
                sides.append(np.clip(np.nan_to_num(uv), -1e4, 1e4).astype(np.float32))
            col, row = np.round(sides[0]).astype(int).T
            h, w = grey.shape
            clear = (col > 3) & (row > 3) & (col < w - 4) & (row < h - 4)
            clear[clear] = ~near[row[clear], col[clear]]
            if clear.sum() < 20:
                continue
            a, b = (cv2.remap(grey, s[:, :1], s[:, 1:], cv2.INTER_LINEAR)[:, 0] for s in sides)
            step = (b - a)[clear]
            rows.append((abs(np.median(step)), (np.abs(step) > 4).mean()))
        return np.mean(rows, axis=0) if len(rows) >= 3 else np.zeros(2)

    step, half = 2.0, 150
    line = np.arange(-half, half + step, step)
    flat = np.stack(np.meshgrid(line, line), -1).reshape(-1, 2)
    slopes = [
        np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)) / 8
        for g, *_ in ready
    ]
    away = np.hypot(*np.meshgrid(np.arange(-75, 76), np.arange(-75, 76))) * step
    rings = {r: (np.abs(away - r) < step / 2).astype(np.float32) for r in range(50, 141, 2)}
    found = []
    for height in range(5, 41, 5):
        total = np.zeros(len(flat), np.float32)
        count = np.zeros(len(flat), np.float32)
        for (_, near, seen, turned), slope in zip(ready, slopes, strict=True):
            spots = np.c_[flat, np.full(len(flat), float(height))]
            uv = cv2.projectPoints(spots, turned, seen.t, seen.K, seen.dist)[0][:, 0]
            col, row = np.round(np.clip(np.nan_to_num(uv, nan=-9), -9, 1e5)).astype(int).T
            clear = (col >= 0) & (row >= 0) & (col < slope.shape[1]) & (row < slope.shape[0])
            clear[clear] = ~near[row[clear], col[clear]]
            total[clear] += np.minimum(slope[row[clear], col[clear]], 20)
            count[clear] += 1
        known = (count >= 2).astype(np.float32).reshape(len(line), -1)
        mean = (total / np.maximum(count, 1)).reshape(known.shape) * known
        for radius, ring in rings.items():
            edges, seen_part = (
                cv2.filter2D(m, cv2.CV_32F, ring, borderType=cv2.BORDER_CONSTANT)
                for m in (mean, known)
            )
            value = np.where(seen_part > 0.4 * ring.sum(), edges / np.maximum(seen_part, 1), 0)
            at = np.unravel_index(value.argmax(), value.shape)
            found.append((float(value[at]), line[at[1]], line[at[0]], radius, height))
    top = sorted(found, reverse=True)[:40]
    good = [(*edge(*f[1:]), *f[1:]) for f in top]
    best = max(f[0] for f in good)
    good = [f for f in good if f[1] >= 0.6 and f[0] >= max(4, 0.4 * best)]
    if not good:
        return {"knowledge": "unknown", "reason": "no_round_edge_found"}
    outer = max(f[4] for f in good)
    start = max((f for f in good if f[4] >= outer - 4), key=lambda f: f[0])
    first = np.array(start[2:], float)
    corners = np.vstack([first, first + np.diag([3.0, 3.0, 2.0, 3.0])])
    fit = minimize(
        lambda v: -edge(*v)[0],
        first,
        method="Nelder-Mead",
        options={"initial_simplex": corners, "xatol": 0.2, "fatol": 0.05, "maxfev": 120},
    )
    contrast, share = edge(*fit.x)
    if share < 0.8 or contrast < 6 or fit.x[3] < LOWEST:
        return {"knowledge": "unknown", "reason": "no_round_edge_found"}
    x, y, radius, height = (round(float(v), 1) for v in fit.x)
    return {
        "knowledge": "estimated",
        "centre_mm": [x, y, height],
        "radius_mm": radius,
        "edge_share": round(float(share), 3),
        "photos": len(photos),
    }
