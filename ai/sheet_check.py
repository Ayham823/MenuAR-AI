"""Experimental second opinion on a finished model, with the printed sheet (``sheet-check-v1``).

    python -m ai.sheet_check <run folder> <engine>

Exit code 0: passed, 2: failed, 3: could not be decided. The result goes to
``<run folder>/<engine>/experimental-check.json``. It decides nothing: ``ai.geometry_check`` alone
says whether a model may be shown, and its file is neither read nor written here.

Two things differ from ``geometry-check-v3``; cameras, photos and every shared limit are the same.

* The food outlines come from ``ai.food_view``: the white of the printed paper tells food from plate,
  sheet and shadow. A photo in which the sheet cannot be read is left out, never guessed.
* A model that is larger than the food fails as well (``model_larger_than_food``). Coverage alone can
  be won by making the model bigger.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

from ai import food_view
from ai import geometry_check as base

FORMAT = "menuar.experimental-check.v1"
VERSION = "sheet-check-v1"
CODES = base.CODES
ORDER = (
    "invalid_mesh",
    "insufficient_camera_registration",
    "insufficient_view_coverage",
    "no_food_geometry",
    "insufficient_food_coverage",
    "model_larger_than_food",
    "inconsistent_silhouettes",
    "sheet_outlines_unavailable",
    "outlines_disagree",
    "cameras_weakly_linked",
    "cameras_unavailable",
    "check_error",
)


@dataclass(frozen=True)
class Limits(base.Limits):
    # the counterpart of min_low_cover (0.9): chosen for symmetry, not fitted to any model
    max_high_excess: float = 0.1  # of the model beyond the food, in the worst quarter of photos
    min_confidence: float = 0.5  # share of the outline that has paper or plate beside it


def outline(image, limits: Limits = Limits()) -> np.ndarray | None:
    """Food outline of one RGB photo, or None when the sheet does not give a sure one."""
    import cv2

    from capture import sheet

    bgr = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    view = food_view.find(bgr, sheet.detect(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)))
    if view.method != "sheet" or view.mask is None or view.confidence < limits.min_confidence:
        return None
    return view.mask


def without_strays(camera, mask, skin) -> tuple[np.ndarray, int]:
    """The outline without separate pieces where the other photos have no food.

    Only whole loose pieces go. The edge of the food is never trimmed, as that would make every
    model look more complete than it is.
    """
    import cv2

    count, labels = cv2.connectedComponents(mask.astype(np.uint8))
    if count <= 2:
        return mask, 0
    uv, z = camera.project(skin)
    if (z <= 0).any():
        return mask, 0
    area = np.zeros(mask.shape, np.uint8)
    cv2.fillConvexPoly(area, cv2.convexHull(np.rint(uv).astype(np.int32)), 1)
    main = 1 + int(np.bincount(labels[labels > 0]).argmax() - 1)
    kept, dropped = mask.copy(), 0
    for i in range(1, count):
        part = labels == i
        if i != main and (part & (area > 0)).sum() < part.sum() / 2:
            kept[part] = False
            dropped += 1
    return kept, dropped


def compare(verts, faces, cameras, *, facts=None, engine="", limits: Limits = Limits(), cut=None):
    """Judge a mesh in the cameras' own space. ``cut`` replaces the outlines in tests."""
    import cv2
    from scipy.spatial import cKDTree

    from ai.geometry_score import sample

    facts = dict(facts or {})
    checks, reasons, warnings, photos = [], [], [], []
    metrics: dict = {"registered_cameras": facts.get("registered")}

    def check(ident, good, value, limit, reason=None):
        state = "unknown" if good is None else "passed" if good else "failed"
        checks.append({"id": ident, "status": state, "value": value, "limit": limit})
        if state == "failed":
            reasons.append(reason)

    def done(undecided=None):
        failed = bool(reasons)
        if undecided:
            reasons.append(undecided)
        ordered = sorted(set(reasons), key=ORDER.index)
        return {
            "format": FORMAT,
            "checker": {"name": "sheet-check", "version": VERSION},
            "experimental": True,
            "decides": False,
            "status": "failed" if failed else "unverified" if undecided else "passed",
            "reason": ordered[0] if ordered else None,
            "reasons": ordered,
            "warnings": sorted(set(warnings)),
            "checks": checks,
            "metrics": metrics,
            "photos": photos,
            "limits": asdict(limits),
        }

    mesh = base.mesh_facts(verts, faces, limits)
    valid = mesh.pop("valid")
    metrics.update(mesh)
    check("mesh_valid", valid, mesh["triangles"], limits.min_faces, "invalid_mesh")
    registered, given = facts.get("registered"), facts.get("input_images")
    if registered is not None and given:
        need = max(limits.min_views, int(np.ceil(limits.min_registered * given)))
        good = registered >= need
        check("camera_registration", good, registered, need, "insufficient_camera_registration")
    error = facts.get("reprojection_px")
    if error is not None:
        good = error <= limits.max_reprojection_px
        reason = "insufficient_camera_registration"
        check("reprojection_error", good, error, limits.max_reprojection_px, reason)
    if not valid:
        return done()
    if len(cameras) < limits.min_views:
        return done("cameras_unavailable")

    everyone = cameras
    cameras = [cameras[i] for i in base.spread(cameras, limits.views)]
    masks = [(cut or outline)(c.image) for c in cameras]
    found = [i for i, mask in enumerate(masks) if mask is not None and mask.any()]
    metrics["photos_compared"] = len(cameras)
    metrics["photos_with_outline"] = len(found)
    need = max(limits.min_views, len(cameras) / 2)
    check("sheet_outlines", len(found) >= need or None, len(found), int(np.ceil(need)))
    if len(found) < need:
        return done("sheet_outlines_unavailable")
    empty = np.zeros(cameras[0].image.shape[:2], bool)
    use, food = base.reference(cameras, [empty if m is None else m for m in masks], limits)
    if food is not None:
        metrics["outlines_agreement"] = round(food["agreement"], 4)
    agree = food is not None and food["agreement"] >= limits.reference_iou and len(use) >= need
    value = metrics.get("outlines_agreement")
    check("outlines_agree", agree or None, value, limits.reference_iou)
    if not agree:
        return done("outlines_disagree")
    gap = round(base.side_gap(everyone, food["middle"]), 1)
    metrics["side_gap_degrees"] = gap
    good = gap <= limits.max_side_gap
    check("all_sides_photographed", good, gap, limits.max_side_gap, "insufficient_view_coverage")

    cover, excess, overlap = [], [], []
    for i in use:
        camera, (mask, strays) = cameras[i], without_strays(cameras[i], masks[i], food["skin"])
        drawn = base.silhouette(camera, verts, faces)
        edge = max(3, int(0.03 * np.sqrt(mask.sum()))) | 1
        wide = cv2.dilate(mask.astype(np.uint8), np.ones((edge, edge), np.uint8)) > 0
        cover.append(float((drawn & mask).sum() / mask.sum()))
        excess.append(float((drawn & ~wide).sum() / max(1, drawn.sum())))
        overlap.append(float((drawn & mask).sum() / (drawn | mask).sum()))
        row = {"name": camera.name, "food_covered": round(cover[-1], 4)}
        photos.append(row | {"model_beyond_food": round(excess[-1], 4), "strays": strays})
    dense, _ = sample(verts, faces, 60_000)
    near = cKDTree(dense).query(food["skin"])[0] <= limits.near * food["width"]
    surface = round(float(near.mean()), 4)
    coverage, low = (round(float(np.percentile(cover, q)), 4) for q in (50, 25))
    high = round(float(np.percentile(excess, 75)), 4)
    iou = round(float(np.median(overlap)), 4)
    metrics.update(
        photos_used=len(use),
        food_coverage=coverage,
        food_coverage_low=low,
        food_surface_coverage=surface,
        model_beyond_food=round(float(np.median(excess)), 4),
        model_beyond_food_high=high,
        model_beyond_food_worst=round(max(excess), 4),
        silhouette_iou_median=iou,
        silhouette_iou_lowest=round(min(overlap), 4),
    )
    absent = min(coverage, surface) < limits.absent
    short = None if absent else "insufficient_food_coverage"
    check("food_present", not absent, min(coverage, surface), limits.absent, "no_food_geometry")
    least = [limits.min_outline_cover, limits.min_surface_cover]
    good = coverage >= least[0] and surface >= least[1]
    check("food_coverage", good, [coverage, surface], least, short)
    check("whole_food", low >= limits.min_low_cover, low, limits.min_low_cover, short)
    good = high <= limits.max_high_excess
    check("model_size", good, high, limits.max_high_excess, "model_larger_than_food")
    good = iou >= limits.min_iou
    check("silhouettes", good, iou, limits.min_iou, "inconsistent_silhouettes")
    reasons[:] = [r for r in reasons if r]
    if max(excess) > limits.max_high_excess >= high:
        warnings.append("model_larger_than_food_in_some_photos")
    if engine.startswith(base.OUTLINE_ENGINES):
        warnings += ["hollows_filled", "silhouettes_not_independent"]
    if "photos_weakly_linked" in facts.get("warnings", []):
        return done("cameras_weakly_linked")
    return done()


def check_run(folder: Path, engine: str) -> dict:
    """Check one finished run. Never raises for a bad model."""
    from ai.textured_ar import read_glb

    started, digest = monotonic(), None
    output = folder / engine / "output"
    try:
        summary = json.loads((output / "summary.json").read_bytes())
        data = (output / summary["package"]["files"]["glb"]["name"]).read_bytes()
        digest = sha256(data).hexdigest()
        photos = sum(1 for p in (folder / "input").iterdir() if p.suffix == ".jpg")
        try:
            mesh = read_glb(data)
            verts, faces = mesh["positions"].astype(np.float64), mesh["faces"]
        except (ValueError, KeyError, IndexError):
            verts, faces = np.zeros((0, 3)), np.zeros((0, 3), int)
        cameras = []
        if (output / "trace.npz").is_file():
            cameras, matrix = base.load_trace(output / "trace.npz")
            verts = verts @ matrix[:3, :3].T + matrix[:3, 3]
        result = compare(
            verts, faces, cameras, facts=base.engine_facts(summary, photos), engine=engine
        )
    except Exception as error:  # an undecided check changes nothing, a crash might
        result = {
            "format": FORMAT,
            "checker": {"name": "sheet-check", "version": VERSION},
            "experimental": True,
            "decides": False,
            "status": "unverified",
            "reason": "check_error",
            "reasons": ["check_error"],
            "warnings": [],
            "checks": [],
            "metrics": {},
            "photos": [],
            "limits": asdict(Limits()),
            "error": type(error).__name__,
        }
    return result | {
        "engine": engine,
        "glb_sha256": digest,
        "seconds": round(monotonic() - started, 1),
    }


def main(argv: list[str] | None = None) -> int:
    folder, engine = (argv or sys.argv[1:])[:2]
    result = check_run(Path(folder), engine)
    target = Path(folder) / engine / "experimental-check.json"
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps(result, indent=1), "utf-8")
    os.replace(draft, target)
    print(json.dumps({k: result[k] for k in ("status", "reasons", "warnings", "seconds")}))
    return CODES[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
