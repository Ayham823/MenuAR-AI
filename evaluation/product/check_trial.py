"""Both model checks on the same damaged copies of finished models, against reference outlines.

    python -m evaluation.product.check_trial <outlines JSON> <new result JSON> <tag>=<run>/<engine>... [other=<GLB>]

Every finished model is judged as it is and after a known change: a part cut away, made larger or
smaller, moved, with plate, sheet or table left on, or replaced by another dish (``other=``). What is right comes from the reference outlines alone: a
copy is good when it covers 90 % of the food and at most 10 % of it lies beyond the food, each in the
worst quarter of the photos. ``tag`` is the first letter of the outline names. Nothing is written
into the run folders.
"""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from ai import geometry_check, sheet_check
from ai.textured_ar import read_glb

SECOND_LOOK, REFERENCE = geometry_check.repaired, geometry_check.reference


def filled(points, shape, width: int) -> np.ndarray:
    import cv2

    mask = np.zeros(shape, np.uint8)
    spots = np.round(np.array(points) * (shape[1] / width) * 16).astype(np.int32)
    cv2.fillPoly(mask, [spots], 1, shift=4)
    return mask > 0


def changed(local, faces, others):
    """``name -> (verts, faces)`` in the model's own axes: y is up, the base is at the lowest y."""
    low, high = local.min(0), local.max(0)
    size, middle = high - low, (low + high) / 2
    base = np.array([middle[0], low[1], middle[2]])
    flat = (local - middle)[:, [0, 2]]
    centre = local[faces].mean(1)
    yield "as built", local, faces
    for scale in (0.8, 0.9, 0.95, 1.05, 1.1, 1.2):
        yield f"scaled {scale}", base + (local - base) * scale, faces
    for stretch in (0.5, 1.5, 2.0):
        yield f"height x{stretch}", base + (local - base) * [1, stretch, 1], faces
    for share in (0.05, 0.1, 0.2, 0.3):
        for name, way in (("x", [1, 0]), ("-x", [-1, 0]), ("z", [0, 1]), ("-z", [0, -1])):
            along = (centre - middle)[:, [0, 2]] @ np.array(way, float)
            limit = np.quantile(flat @ np.array(way, float), 1) - share * size[[0, 2]] @ np.abs(way)
            yield f"{share:.0%} cut from {name}", local, faces[along < limit]
    for share in (0.05, 0.1, 0.2):
        yield f"moved {share:.0%}", local + [share * size[0], 0, 0], faces
    turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    square = np.maximum(np.abs(np.cos(turn)), np.abs(np.sin(turn)))[:, None]
    for name, reach, side in (
        ("small plate left on", 0.45, 1),
        ("plate left on", 0.56, 1),
        ("sheet left on", 0.75, square),
        ("table left on", 1.5, square),
    ):
        ring = np.c_[np.cos(turn), np.zeros(48), np.sin(turn)] / side * reach * size.max() + base
        n = len(local)
        disc = np.array([[n + 48, n + k, n + (k + 1) % 48] for k in range(48)])
        yield name, np.vstack([local, ring, base]), np.vstack([faces, disc])
    for name, other in others.items():  # as large as the right model and in the same place
        verts = other["positions"].astype(float)
        bottom, top = verts.min(0), verts.max(0)
        foot = np.array([(bottom[0] + top[0]) / 2, bottom[1], (bottom[2] + top[2]) / 2])
        scale = size[[0, 2]].max() / (top - bottom)[[0, 2]].max()
        yield f"another dish: {name}", (verts - foot) * scale + base, other["faces"]


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    outlines = json.loads(Path(argv[0]).read_bytes())
    target = Path(argv[1])
    if target.exists():
        raise SystemExit("the result file exists")
    # a long run can be stopped and started again: finished rows wait beside the result
    parked = target.with_suffix(".partial.jsonl")
    rows = (
        [json.loads(x) for x in parked.read_text("utf-8").splitlines()] if parked.exists() else []
    )
    finished = {(row["model"], row["change"]) for row in rows}
    limits = sheet_check.Limits()
    others = {
        Path(item[6:]).stem: read_glb(Path(item[6:]).read_bytes())
        for item in argv[2:]
        if item.startswith("other=")
    }
    for item in argv[2:]:
        if item.startswith("other="):
            continue
        tag, where = item.split("=", 1)
        run, engine = Path(where).parent, Path(where).name
        output = run / engine / "output"
        summary = json.loads((output / "summary.json").read_bytes())
        data = (output / summary["package"]["files"]["glb"]["name"]).read_bytes()
        mesh = read_glb(data)
        cameras, matrix = geometry_check.load_trace(output / "trace.npz")
        up = matrix[:3, 1] / np.linalg.norm(matrix[:3, 1])
        photos = sum(1 for p in (run / "input").iterdir() if p.suffix == ".jpg")
        facts = geometry_check.engine_facts(summary, photos)
        picked = [cameras[i] for i in geometry_check.spread(cameras, limits.views)]
        truth = {}
        for camera in picked:
            entry = outlines["photos"].get(tag + Path(camera.name).stem)
            if entry:
                shape = camera.image.shape[:2]
                truth[camera.name] = filled(entry["food"], shape, entry["size"][0])
        known = {}  # the outlines do not depend on the model, so each is cut once

        def cutter(make):
            def cut(images):
                key = make.__name__, len(images), float(images[0].sum())
                if key not in known:
                    known[key] = make(images)
                return known[key]

            cut.__name__ = make.__name__
            return cut

        def one(image):
            key = "sheet", float(image.sum())
            if key not in known:
                known[key] = sheet_check.outline(image)
            return known[key]

        # the second look at the outlines does not see the model either
        ready = []

        def repaired(seen, masks, second_look=SECOND_LOOK):
            if not ready:
                ready.append(second_look(seen, masks))
            return ready[0]

        def reference(seen, masks, limits, volumes=known):
            key = "volume", tuple(int(m.sum()) for m in masks), tuple(c.name for c in seen)
            if key not in volumes:
                volumes[key] = REFERENCE(seen, masks, limits)
            return volumes[key]

        geometry_check.repaired, geometry_check.reference = repaired, reference
        segment = cutter(geometry_check.cut_out), cutter(geometry_check.plate_contrast)
        local, faces = mesh["positions"].astype(float), mesh["faces"]
        for name, verts, tris in changed(local, faces, others):
            if (f"{run.name[:8]} {engine}", name) in finished:
                continue
            verts = verts @ matrix[:3, :3].T + matrix[:3, 3]
            cover, beyond = [], []
            for camera in picked:
                if camera.name in truth:
                    food = truth[camera.name]
                    drawn = geometry_check.silhouette(camera, verts, tris)
                    cover.append((drawn & food).sum() / food.sum())
                    beyond.append((drawn & ~food).sum() / max(1, drawn.sum()))
            low, high = float(np.percentile(cover, 25)), float(np.percentile(beyond, 75))
            v3 = geometry_check.compare(
                verts, tris, cameras, facts=facts, engine=engine, up=up, segment=segment
            )
            new = sheet_check.compare(verts, tris, cameras, facts=facts, engine=engine, cut=one)
            rows.append(
                {
                    "model": f"{run.name[:8]} {engine}",
                    "glb_sha256": sha256(data).hexdigest(),
                    "change": name,
                    "reference_photos": len(cover),
                    "reference_coverage_low": round(low, 4),
                    "reference_beyond_high": round(high, 4),
                    "good": low >= 0.9 and high <= 0.1,
                    "geometry_check": {k: v3[k] for k in ("checker", "status", "reasons")}
                    | {"food_coverage_low": v3["metrics"]["food_coverage_low"]},
                    "sheet_check": {k: new[k] for k in ("status", "reasons")}
                    | {
                        k: new["metrics"].get(k)
                        for k in ("food_coverage_low", "model_beyond_food_high")
                    },
                }
            )
            with parked.open("a", encoding="utf-8") as file:
                file.write(json.dumps(rows[-1]) + "\n")
            print(name, f"{low:.3f} {high:.3f}", rows[-1]["good"], v3["status"], new["status"])
            sys.stdout.flush()

    def count(key):
        bad, good = ([r for r in rows if r["good"] is g] for g in (False, True))
        return {
            "bad_copies": len(bad),
            "bad_passed": sum(r[key]["status"] == "passed" for r in bad),
            "good_copies": len(good),
            "good_refused": sum(r[key]["status"] == "failed" for r in good),
            "undecided": sum(r[key]["status"] == "unverified" for r in rows),
        }

    result = {
        "format": "menuar.check-trial.v1",
        "outlines_sha256": sha256(Path(argv[0]).read_bytes()).hexdigest(),
        "outlines_reviewed_by_a_person": bool(outlines["reviewed"]),
        "summary": {k: count(k) for k in ("geometry_check", "sheet_check")},
        "rows": rows,
    }
    target.write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
