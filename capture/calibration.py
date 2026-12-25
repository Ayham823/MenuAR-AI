"""Phone camera calibration and the known-object test, from one set of photos.

The set shows the sheet with a box of known height on it; the check marker (id 0) is glued to the
top of the box. The lens is calibrated on every second photo only, and the box is then measured in
the other photos, so the error is not measured on the photos that fitted the lens.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

from capture import session, sheet

MAX_ERROR = 0.01
MIN_PHOTOS = 12


def calibrate(
    folder: Path, side_mm: float, height_mm: float, scale: sheet.PrintScale | None = None
) -> dict:
    rows, seen, _ = session.observe(folder)
    if not seen:
        raise SystemExit(f"no readable photos in {folder}")
    main = Counter(session.lens(rows[n]) for n in seen).most_common(1)[0][0]
    names = [
        n
        for n in seen
        if session.lens(rows[n]) == main
        and sum(m in sheet.CENTRES for m in seen[n]) >= sheet.MIN_MARKERS
    ]
    size = tuple(main[:2])
    result = {
        "schema": session.CALIBRATION,
        "sheet": sheet.VERSION,
        "made": date.today().isoformat(),
        "phone": main[2],
        "lens": list(main),
        "photos": {n: rows[n]["sha256"] for n in names},
        "left_out": [n for n in rows if n not in names],
        "print_measured": scale is not None,
    }
    if not session.has_camera_data(main):
        return result | {"passed": False, "reason": "these are not the original photo files"}
    if len(names) < MIN_PHOTOS:
        return result | {"passed": False, "reason": f"needs {MIN_PHOTOS} photos of one lens"}
    fit = sheet.solve({n: seen[n] for n in names[::2]}, size, None, scale)
    test = fit and sheet.solve({n: seen[n] for n in names[1::2]}, size, fit.camera, scale)
    final = sheet.solve({n: seen[n] for n in names}, size, None, scale)
    if not (fit and test and final):
        return result | {"passed": False, "reason": "the sheet positions could not be computed"}
    result |= {
        "camera": final.camera.as_dict(),
        "focal_uncertainty": round(final.focal_sd / final.camera.K[0, 0], 5),
        "focal_half_set_change": round(fit.camera.K[0, 0] / final.camera.K[0, 0] - 1, 5),
        "rms_px": round(final.rms_px, 3),
        "elevations_deg": sorted(round(p.elevation) for p in final.poses.values()),
        "page_join_mm_mm_deg": [round(v, 2) for v in final.join],
    }
    found = sheet.check_marker(test, seen)
    if found is None:
        return result | {"passed": False, "reason": "the check marker was not seen in two photos"}
    errors = {
        "side": found["side_mm"] / side_mm - 1,
        "height": found["height_mm"] / height_mm - 1,
    }
    return result | {
        "object": {k: round(v, 3) for k, v in found.items()},
        "ruler_mm": {"side": side_mm, "height": height_mm},
        "error": {k: round(v, 5) for k, v in errors.items()},
        "limit": MAX_ERROR,
        "passed": max(map(abs, errors.values())) <= MAX_ERROR,
    }
