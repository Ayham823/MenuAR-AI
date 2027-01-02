"""How far does tracking without the printed sheet get on real photos?

    python tests/product_ui/sheet/markerless.py <photo folder> <reference.json>

Links each photo to the one before it by image features and adds up the turns. The places of a
finished build serve as the reference, so this is an evaluation afterwards and no live tracking.
``no sheet`` hides the printed squares, which a table without the sheet would not have. The distance
between two photos has no scale in this method, so only the direction of view is compared.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from capture import sheet

FEWEST = 15  # matches that must agree before a turn counts as found


def turn(r):
    return float(np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))))


def features(gray, pose, k, bend, hide, finder):
    mask = np.full(gray.shape, 255, np.uint8)
    if hide:
        r, t = np.array(pose["R"], float), np.array(pose["t_mm"], float)
        rotation = cv2.Rodrigues(r)[0]
        for x, y in sheet.CENTRES.values():
            h = sheet.MARKER_MM / 2 + 4
            corners = np.float32(
                [[x - h, y - h, 0], [x + h, y - h, 0], [x + h, y + h, 0], [x - h, y + h, 0]]
            )
            if ((corners @ r.T + t)[:, 2] > 1).all():
                points = cv2.projectPoints(corners, rotation, t, k, bend)[0]
                cv2.fillConvexPoly(mask, np.int32(points.reshape(-1, 2)), 0)
    return finder.detectAndCompute(gray, mask)


def step(a, b, k, bend):
    """Rotation from photo a to photo b, or None when too little agrees."""
    if a[1] is None or b[1] is None or len(a[0]) < FEWEST or len(b[0]) < FEWEST:
        return None, 0
    pairs = [
        p[0]
        for p in cv2.BFMatcher().knnMatch(a[1], b[1], k=2)
        if len(p) == 2 and p[0].distance < 0.75 * p[1].distance
    ]
    if len(pairs) < FEWEST:
        return None, len(pairs)
    p = cv2.undistortPoints(np.float32([a[0][m.queryIdx].pt for m in pairs]), k, bend)
    q = cv2.undistortPoints(np.float32([b[0][m.trainIdx].pt for m in pairs]), k, bend)
    cv2.setRNGSeed(1)
    try:
        found, inside = cv2.findEssentialMat(p, q, np.eye(3), cv2.RANSAC, 0.999, 1.5 / k[0, 0])
    except cv2.error:  # Two photos from nearly the same place give no usable equation.
        return None, 0
    if found is None or found.shape != (3, 3):
        return None, 0
    good, r, _, _ = cv2.recoverPose(found, p, q, np.eye(3), mask=inside)
    return (r, good) if good >= FEWEST else (None, good)


def main(folder, reference):
    found = json.loads(Path(reference).read_text("utf-8"))
    f, cx, cy, bend = found["camera"]["params"]
    k, bend = np.array([[f, 0, cx - 0.5], [0, f, cy - 0.5], [0, 0, 1]]), np.array([bend, 0, 0, 0])
    names = sorted(found["poses"])
    poses = [found["poses"][n] for n in names]
    grays = [cv2.imread(str(Path(folder) / n), cv2.IMREAD_GRAYSCALE) for n in names]
    true = [np.array(p["R"], float) for p in poses]
    finder = cv2.SIFT_create(3000)
    for title, hide in (("whole picture", False), ("no sheet", True)):
        seen = [features(g, p, k, bend, hide, finder) for g, p in zip(grays, poses, strict=True)]
        steps = [step(a, b, k, bend)[0] for a, b in zip(seen, seen[1:], strict=False)]
        moved = [b @ a.T for a, b in zip(true, true[1:], strict=False)]
        errors = [turn(s @ m.T) for s, m in zip(steps, moved, strict=True) if s is not None]
        q = np.percentile(errors, [50, 90, 100]) if errors else [np.nan] * 3
        print(f"{title}: {len(errors)} of {len(steps)} steps found, error of a step "
              f"median {q[0]:.1f}, 90 % {q[1]:.1f}, most {q[2]:.1f} degrees")  # fmt: skip
        print(f"  true turn of a step: median {np.median([turn(m) for m in moved]):.1f} degrees")
        for length in [n for n in (2, 4, 10, 20, 40) if n < len(true)]:
            drift, broken = [], 0
            for i in range(len(true) - length):
                part = steps[i : i + length]
                if any(s is None for s in part):
                    broken += 1
                    continue
                total = np.eye(3)
                for s in part:
                    total = s @ total
                drift.append(turn(total @ (true[i + length] @ true[i].T).T))
            within = sum(d <= 10 for d in drift)
            middle = f"{np.median(drift):.1f}" if drift else "-"
            print(f"  {length} photos without the sheet: drift median {middle}, within 10 degrees "
                  f"{within} of {len(true) - length}, chain broken {broken}")  # fmt: skip


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
