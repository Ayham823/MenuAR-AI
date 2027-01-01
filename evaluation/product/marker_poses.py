"""How far single-photo marker poses are from the linked reference of the same session.

    python -m evaluation.product.marker_poses <photos> <reference JSON> <new JSON file>

``printed``   every marker where the layout says it is
``one_page``  the page with more markers in view, the other page is ignored
``located``   every marker where the session's own reference found it (taped and curled paper)

It also counts what the current solver of ``integration/e06/poses.py`` accepts and refuses. The same photos gave the reference, so this measures agreement, not accuracy. The lens of the
reference is used for the first three.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from capture import sheet
from evaluation.product.marker_reference import raw_markers


def turn_between(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.degrees(np.arccos(np.clip((np.trace(a @ b.T) - 1) / 2, -1, 1))))


def pose_of(board, image, K, dist):
    import cv2

    ok, r, t = cv2.solvePnP(board, image, K, dist, flags=cv2.SOLVEPNP_SQPNP)
    if not ok:
        return None
    r, t = cv2.solvePnPRefineLM(board, image, K, dist, r, t)
    seen = cv2.projectPoints(board, r, t, K, dist)[0].reshape(-1, 2)
    off = np.linalg.norm(seen - image, axis=1)
    return cv2.Rodrigues(r)[0], t.ravel(), float(np.sqrt((off**2).mean()))


def describe(rows: list[dict], photos: int) -> dict:
    def at(key, share):
        return round(float(np.percentile([r[key] for r in rows], share)), 2) if rows else None

    return {
        "photos_with_pose": len(rows),
        "photos": photos,
        "position_off_mm_median": at("mm", 50),
        "position_off_mm_p90": at("mm", 90),
        "turn_off_deg_median": at("deg", 50),
        "turn_off_deg_p90": at("deg", 90),
        "azimuth_off_deg_median": at("azimuth", 50),
        "azimuth_off_deg_p90": at("azimuth", 90),
        "corner_rms_px_median": at("rms", 50),
    }


def main(argv: list[str]) -> int:
    import cv2

    photos, source, target = map(Path, argv)
    if target.exists():
        raise SystemExit(f"refusing to replace {target}")
    known = json.loads(source.read_text("utf-8"))
    f, cx, cy, k = known["camera"]["params"]
    K, dist = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]]), np.array([k, 0, 0, 0, 0.0])
    located = {int(m): np.array(q) for m, q in known["markers_mm"].items()}
    printed = {m: np.c_[sheet.corners(m), np.zeros(4)] for m in sheet.CENTRES}
    files = sorted(photos.glob("*.jpg"))
    rows = {way: [] for way in ("printed", "one_page", "located")}

    def add(way, name, R, t, rms):
        want = known["poses"].get(name)
        if want is None:
            return
        W, w = np.array(want["R"]), np.array(want["t_mm"])
        a, b = -R.T @ t, -W.T @ w
        around = np.degrees(np.arctan2(a[1], a[0]) - np.arctan2(b[1], b[0]))
        rows[way].append(
            {
                "photo": name,
                "mm": float(np.linalg.norm(a - b)),
                "deg": turn_between(R, W),
                "azimuth": abs(float((around + 180) % 360 - 180)),
                "rms": rms,
            }
        )

    for path in files:
        found = raw_markers(cv2.imread(str(path), cv2.IMREAD_GRAYSCALE))
        ids = [m for m in found if m in sheet.CENTRES]
        sides = (
            [m for m in ids if sheet.CENTRES[m][0] < 0],
            [m for m in ids if sheet.CENTRES[m][0] > 0],
        )
        for way, use, board in (
            ("printed", ids, printed),
            ("one_page", max(sides, key=len), printed),
            ("located", [m for m in ids if m in located], located),
        ):
            if len(use) < 2:
                continue
            made = pose_of(
                np.concatenate([board[m] for m in use]),
                np.concatenate([found[m] for m in use]),
                K,
                dist,
            )
            if made:
                add(way, path.name, *made)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integration/e06"))
    import poses

    images = {p.name: cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in files}
    solved = poses.solve(
        {n: sheet.detect(g) for n, g in images.items()},
        {n: g.shape[::-1] for n, g in images.items()},
    )
    reasons: dict[str, int] = {}
    for found in solved.values():
        key = found.get("reason") or "measured"
        reasons[key] = reasons.get(key, 0) + 1
    result = {
        "format": "menuar.marker-poses.v1",
        "reference": source.name,
        "ways": {way: describe(found, len(files)) for way, found in rows.items()},
        "product_solver": reasons,
        "photo_rows": {w: r for w, r in rows.items() if r},
    }
    target.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "photo_rows"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
