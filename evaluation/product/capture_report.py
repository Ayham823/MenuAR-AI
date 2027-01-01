"""Runs the capture checks over the photos of one recorded session and counts the results.

    python -m evaluation.product.capture_report <photos> <new JSON file> [reference JSON]

The reference (``marker_reference``) adds the food's size on the sheet and the distance limits.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

from ai import capture_check, capture_limits, food_view
from integration.e06 import contract


def main(argv: list[str]) -> int:
    photos, target = Path(argv[0]), Path(argv[1])
    if target.exists():
        raise SystemExit(f"refusing to replace {target}")
    known = json.loads(Path(argv[2]).read_text("utf-8")) if len(argv) > 2 else None
    K = dist = None
    if known:
        f, cx, cy, k = known["camera"]["params"]
        K, dist = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]]), np.array([k, 0, 0, 0, 0.0])
    rows, seen, before = [], [], set()
    for path in sorted(photos.glob("*.jpg")):
        data = path.read_bytes()
        digest = sha256(data).hexdigest()
        place = known["poses"].get(path.name) if known else None
        pose = (np.array(place["R"]), np.array(place["t_mm"])) if place else None
        got = capture_check.observe(
            data,
            path.stem,
            "food",
            pose=pose,
            K=K if pose else None,
            dist=dist,
            sheet_required=True,
            repeat=digest in before,
        )
        before.add(digest)
        contract.FoodObservation.model_validate(got["foodObservation"])
        contract.FrameQuality.model_validate(got["frameQuality"])
        mask = got.pop("mask")
        if pose and mask is not None and got["details"]["method"] == "sheet":
            seen.append(food_view.Seen(mask, *pose, K, dist))
        rows.append(got)
    quality = [r["frameQuality"] for r in rows]
    result = {
        "versions": [capture_check.VERSION, food_view.VERSION, capture_limits.VERSION],
        "photos": len(rows),
        "accepted": sum(q["accepted"] for q in quality),
        "refused": Counter(r for q in quality for r in q["rejectionReasons"]),
        "warnings": Counter(r for q in quality for r in q["warnings"]),
        "clipping": Counter(str(q["clipping"]) for q in quality),
        "outline_from": Counter(r["details"].get("method") for r in rows),
        "ms_median": float(np.median([q["processingTime"] for q in quality])),
        "ms_p95": float(np.percentile([q["processingTime"] for q in quality], 95)),
    }
    if known and len(seen) >= 3:
        some = [seen[i] for i in np.unique(np.linspace(0, len(seen) - 1, 24).astype(int))]
        result["food"] = food_view.solid(some, step=3)
        camera = known["camera"]
        limits = capture_limits.limits((camera["width"], camera["height"]), K, food=result["food"])
        contract.PhysicalConstraints.model_validate(limits)
        result["limits"] = limits
        far = [p["distance_mm"] for p in known["poses"].values()]
        result["distance_mm_median"] = float(np.median(far))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result | {"rows": rows}, indent=1) + "\n", "utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
