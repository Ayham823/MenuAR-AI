"""Measured defects of a finished model, as evidence and not as advice (``model-evidence-v1``).

    python -m ai.model_evidence <run folder> <engine> <new JSON file>

Reads a run and writes one new file in the shape of ``ReconstructionEvidence`` in
``integration/e06/contract.py``. The verdict stays that of ``ai.geometry_check``: nothing here
accepts, refuses or repairs a model, and nothing here says from where to photograph next.

Places are in ``display_z_up``: the axes of the sheet under the model (x right, y back, z up) in the
unit of the GLB file, which is no measured length.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

VERSION = "model-evidence-v1"
WELD = 1e-5  # of the model's size; seams of the texture split vertices that belong together
HOLE = 0.02  # of the model's size: shorter gaps in the surface are not listed
MISFIT = 0.03  # share of the food's pixels that a listed silhouette difference has in one photo
PHOTOS = 2  # a place is listed when at least so many photos show it
NEAR = 0.15  # of the model's size: differences closer than this are one defect
SURE = 0.6  # confidence of an outline that may testify
STATUS = {"passed": "accepted", "failed": "rejected"}


def upright(points):
    """GLB axes (y up) to z up."""
    points = np.asarray(points, float)
    return np.stack([points[..., 0], -points[..., 2], points[..., 1]], -1)


def welded(verts, faces):
    size = float(np.ptp(verts, axis=0).max()) or 1.0
    _, first, same = np.unique(
        np.round(verts / (size * WELD)).astype(np.int64),
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    joined = same.ravel()[faces]
    whole = (
        (joined[:, 0] != joined[:, 1])
        & (joined[:, 1] != joined[:, 2])
        & (joined[:, 2] != joined[:, 0])
    )
    return verts[first], joined[whole], size


def surface(verts, faces) -> tuple[dict, list[dict]]:
    """Open edges, edges shared by more than two triangles, and separate parts."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    verts, faces, size = welded(verts, faces)
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    edges, uses = np.unique(edges, axis=0, return_counts=True)
    defects = []

    def groups(pairs):
        ids, flat = np.unique(pairs, return_inverse=True)
        flat = flat.reshape(-1, 2)
        graph = coo_matrix((np.ones(len(flat)), (flat[:, 0], flat[:, 1])), shape=[len(ids)] * 2)
        label = connected_components(graph, directed=False)[1]
        for k in range(label.max() + 1 if len(ids) else 0):
            length = np.linalg.norm(
                np.diff(verts[pairs[label[flat[:, 0]] == k]], axis=1)[:, 0], axis=1
            )
            yield verts[ids[label == k]], float(length.sum())

    open_edges, crowded = edges[uses == 1], edges[uses > 2]
    holes = [(spots, length) for spots, length in groups(open_edges) if length >= HOLE * size]
    for spots, length in sorted(holes, key=lambda h: -h[1])[:20]:
        defects.append(defect("hole", spots.mean(0), length, 1.0))
    for spots, length in sorted(groups(crowded), key=lambda h: -h[1])[:20]:
        defects.append(defect("non_manifold_edges", spots.mean(0), length or None, 1.0))
    pairs = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]]])
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=[len(verts)] * 2)
    label = connected_components(graph, directed=False)[1][faces[:, 0]]
    corner = verts[faces]
    area = np.linalg.norm(
        np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1
    )
    part, label = np.unique(label, return_inverse=True)
    share = np.bincount(label, weights=area) / max(area.sum(), 1e-30)
    main = int(share.argmax())
    loose = [k for k in range(len(part)) if k != main and share[k] > 0.001]
    for k in sorted(loose, key=lambda k: -share[k])[:20]:
        spots = corner[label == k].reshape(-1, 3)
        reach = float(np.ptp(spots, axis=0).max()) or None
        defects.append(defect("separate_part", spots.mean(0), reach, 1.0))
    facts = {
        "triangles": float(len(faces)),
        "openEdges": float(len(open_edges)),
        "holes": float(len(holes)),
        "nonManifoldEdges": float(len(crowded)),
        "parts": float(1 + len(loose)),
        "looseAreaShare": round(float(share[loose].sum()), 5) if loose else 0.0,
    }
    for axis, length in zip(("extentX", "extentY", "extentZ"), np.ptp(verts, axis=0), strict=True):
        facts[axis] = round(float(length), 5)
    return facts, defects


def defect(kind, place, extent, confidence) -> dict:
    return {
        "kind": kind,
        "location": None if place is None else [round(float(v), 5) for v in place],
        "extent": None if not extent else round(float(extent), 5),
        "confidence": None if confidence is None else round(float(confidence), 3),
    }


@dataclass
class Witness:
    """One photo with a trusted food outline."""

    camera: object  # ``ai.geometry_check.Camera``
    mask: np.ndarray


def witnesses(cameras) -> list[Witness]:
    """Photos whose outline is measured against the printed sheet. Others do not testify."""
    import cv2

    from ai import food_view
    from capture import sheet

    found = []
    for camera in cameras:
        bgr = cv2.cvtColor(camera.image, cv2.COLOR_RGB2BGR)
        view = food_view.find(bgr, sheet.detect(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)))
        if view.mask is not None and view.method == "sheet" and view.confidence >= SURE:
            found.append(Witness(camera, view.mask))
    return found


def silhouettes(verts, faces, seen: list[Witness], world_to_display) -> tuple[dict, list[dict]]:
    """Where the model is smaller or larger than the food in the photos.

    ``verts`` are in the cameras' space. A place is the model's own point nearest to the difference,
    so for missing food it lies at the border of the gap.
    """
    import cv2

    from ai.geometry_check import silhouette

    used = verts[np.unique(faces)]
    size = float(np.ptp(used, axis=0).max())
    rows, marks = [], {"food_missing": [], "model_beyond_food": []}
    for number, photo in enumerate(seen):
        drawn = silhouette(photo.camera, verts, faces)
        food = photo.mask
        wide = max(3, int(0.03 * np.sqrt(food.sum()))) | 1
        brush = np.ones((wide, wide), np.uint8)
        grown = cv2.dilate(food.astype(np.uint8), brush) > 0
        model = cv2.dilate(drawn.astype(np.uint8), brush) > 0
        rows.append(
            (
                (drawn & food).sum() / food.sum(),
                (drawn & ~grown).sum() / max(1, drawn.sum()),
                (drawn & food).sum() / (drawn | food).sum(),
            )
        )
        uv, depth = photo.camera.project(used)
        for kind, off in (("food_missing", food & ~model), ("model_beyond_food", drawn & ~grown)):
            count, label, stats, middles = cv2.connectedComponentsWithStats(off.astype(np.uint8))
            for k in range(1, count):
                if stats[k, cv2.CC_STAT_AREA] < MISFIT * food.sum():
                    continue
                away = np.linalg.norm(uv - middles[k], axis=1)
                away[depth <= 0] = np.inf
                # of the points that fall near the spot, the one closest to the camera
                close = np.flatnonzero(away <= away.min() + 2)
                marks[kind].append(
                    (
                        used[close[depth[close].argmin()]],
                        stats[k, cv2.CC_STAT_AREA] / food.sum(),
                        number,
                    )
                )
    if not rows:
        return {"photosCompared": 0.0}, []
    cover, beyond, overlap = np.array(rows).T
    facts = {
        "photosCompared": float(len(rows)),
        "foodCoveredMedian": round(float(np.median(cover)), 4),
        "foodCoveredLowest": round(float(cover.min()), 4),
        "modelBeyondFoodMedian": round(float(np.median(beyond)), 4),
        "modelBeyondFoodHighest": round(float(beyond.max()), 4),
        "overlapMedian": round(float(np.median(overlap)), 4),
        "overlapLowest": round(float(overlap.min()), 4),
    }
    defects = []
    for kind, spots in marks.items():
        while spots:
            seed = max(spots, key=lambda s: s[1])[0]
            group = [s for s in spots if np.linalg.norm(s[0] - seed) <= NEAR * size]
            spots = [s for s in spots if np.linalg.norm(s[0] - seed) > NEAR * size]
            photos = {s[2] for s in group}
            if len(photos) >= PHOTOS:
                place = np.mean([s[0] for s in group], axis=0)
                place = upright(world_to_display[:3, :3] @ place + world_to_display[:3, 3])
                # share of the trusted photos that show the same difference
                defects.append(defect(kind, place, None, len(photos) / len(rows)))
    return facts, sorted(defects, key=lambda d: -d["confidence"])


def texture(summary: dict, metrics: dict) -> tuple[dict, list[dict]]:
    facts, defects = {}, []
    covered = (summary.get("texture") or {}).get("coverage")
    if covered is not None:
        facts["colouredShare"] = float(covered)
        if covered < 1:
            # the engine fills the rest in from neighbours, so its colour was never photographed
            defects.append(defect("texture_not_photographed", None, None, None))
    if metrics.get("texture_psnr_db") is not None:
        facts["photoPsnrDb"] = float(metrics["texture_psnr_db"])
    return facts, defects


def evidence(folder: Path, engine: str, model_id: str | None = None, captures: dict | None = None):
    """``captures`` maps the photo names of the run to capture ids; without it the names are used."""
    from ai.geometry_check import load_trace
    from ai.textured_ar import read_glb

    output = folder / engine / "output"
    summary = json.loads((output / "summary.json").read_bytes())
    mesh = read_glb((output / summary["package"]["files"]["glb"]["name"]).read_bytes())
    display, faces = mesh["positions"].astype(np.float64), mesh["faces"]
    checked = folder / engine / "geometry-check.json"
    check = json.loads(checked.read_bytes()) if checked.is_file() else {}
    metrics = check.get("metrics", {})
    geometry, defects = surface(upright(display), faces)
    outline, names = {"photosCompared": 0.0}, []
    if (output / "trace.npz").is_file():
        cameras, matrix = load_trace(output / "trace.npz")
        names = [c.name for c in cameras]
        world = display @ matrix[:3, :3].T + matrix[:3, 3]
        outline, more = silhouettes(world, faces, witnesses(cameras), np.linalg.inv(matrix))
        defects += more
    for name, key in (
        ("checkFoodCoverage", "food_coverage"),
        ("checkFoodCoverageLow", "food_coverage_low"),
        ("checkBackgroundShare", "background_share"),
        ("checkSideGapDegrees", "side_gap_degrees"),
    ):
        if metrics.get(key) is not None:
            outline[name] = float(metrics[key])
    look, more = texture(summary, metrics)
    defects += more
    defects += [defect(f"check_{r}", None, None, None) for r in check.get("reasons", [])]
    guessed = set(summary.get("estimated", [])) | set(check.get("warnings", []))
    defects += [defect(g, None, None, None) for g in sorted(guessed)]
    return {
        "modelId": model_id or folder.name,
        "engineVersion": summary.get("version", engine),
        "coordinateFrame": "display_z_up",
        "geometryMeasurements": geometry,
        "silhouetteMeasurements": outline,
        "textureMeasurements": look,
        "observedDefects": defects,
        "confidence": None,
        "verificationStatus": STATUS.get(check.get("status"), "not_checked"),
        "sourceCaptureIds": [(captures or {}).get(n, n) for n in names],
    }


def main(argv: list[str]) -> int:
    folder, engine, target = Path(argv[0]), argv[1], Path(argv[2])
    if target.exists():
        raise SystemExit(f"refusing to replace {target}")
    found = evidence(folder, engine)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(found, indent=1) + "\n", "utf-8")
    print(json.dumps(found, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
