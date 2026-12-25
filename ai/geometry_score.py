"""Measure a 3D food model against a known shape: accuracy, completeness, size, volume and time.

Two kinds of reference are supported: another mesh in the same position (``score_mesh``) and an
overhead depth image (``score_depth``, built on :mod:`ai.depth_reference`). Lengths go in as
metres and come out as millimetres; volumes come out as millilitres.
"""

from __future__ import annotations

import numpy as np

from ai import depth_reference as dr

VERSION = "geometry-score-v1"
LIMITS_MM = (1.0, 2.0, 5.0)
EXACT = 1e-7  # metres; a smaller distance counts as touching


# ---------------------------------------------------------------- distances


def sample(verts: np.ndarray, faces: np.ndarray, count: int, seed: int = 0):
    """``(points, triangle ids)`` spread evenly over the surface area."""
    a, b, c = (verts[faces[:, k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if not len(faces) or area.sum() <= 0:
        raise ValueError("the mesh has no surface")
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(faces), count, p=area / area.sum())
    r, q = np.sqrt(rng.random(count))[:, None], rng.random(count)[:, None]
    return (1 - r) * a[pick] + r * (1 - q) * b[pick] + r * q * c[pick], pick


def to_triangle(p: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Distance from each point to its triangle (interior or nearest edge)."""
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    flat = size <= 1e-20
    unit = normal / np.where(flat, 1, size)[:, None]
    inside = ~flat
    best = np.full(len(p), np.inf)
    for s, e in ((a, b), (b, c), (c, a)):
        edge = e - s
        length = (edge**2).sum(axis=1)
        k = np.clip(((p - s) * edge).sum(axis=1) / np.where(length > 0, length, 1), 0, 1)
        best = np.minimum(best, np.linalg.norm(s + k[:, None] * edge - p, axis=1))
        inside &= (np.cross(edge, p - s) * unit).sum(axis=1) >= 0
    return np.where(inside, np.abs(((p - a) * unit).sum(axis=1)), best)


def to_surface(points, verts, faces, count: int = 200_000, near: int = 8, seed: int = 1):
    """Distance from points to a mesh, never below the true distance.

    Dense samples plus every triangle's centre give the first candidates, measured exactly. Close
    points, where a missed thin triangle would matter, are then checked against every triangle
    that could still be nearer. Farther away the samples are close enough.
    """
    from scipy.spatial import cKDTree

    dense, owner = sample(verts, faces, count, seed)
    corners = verts[faces]
    centre = corners.mean(axis=1)
    tree = cKDTree(np.r_[dense, centre])
    owner = np.r_[owner, np.arange(len(faces))]
    near = min(near, len(owner))
    out = np.empty(len(points))
    for at in range(0, len(points), 20_000):
        p = points[at : at + 20_000]
        tri = corners[owner[tree.query(p, near)[1]].ravel()]
        far = to_triangle(np.repeat(p, near, axis=0), tri[:, 0], tri[:, 1], tri[:, 2])
        out[at : at + 20_000] = far.reshape(len(p), near).min(axis=1)

    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(normal, axis=1)
    normal /= np.where(size > 0, size, 1)[:, None]
    spacing = np.sqrt(size.sum() / 2 / count)
    close = np.flatnonzero((out < 5 * spacing) & (out > EXACT))
    reach = np.linalg.norm(corners - centre[:, None], axis=2).max(axis=1)
    # Triangles of similar size share one search radius.
    group = np.floor(np.log2(np.maximum(reach, 1e-12)))
    for g in np.unique(group):
        members = np.flatnonzero(group == g)
        centres = cKDTree(centre[members])
        for at in range(0, len(close), 5_000):
            ids = close[at : at + 5_000]
            found = centres.query_ball_point(points[ids], out[ids] + reach[members].max())
            who = np.repeat(ids, [len(x) for x in found])
            if not len(who):
                continue
            which = members[np.concatenate(found).astype(int)]
            # The triangle's own plane is a quick lower limit of its distance.
            plane = np.abs(((points[who] - centre[which]) * normal[which]).sum(axis=1))
            who, which = who[plane < out[who]], which[plane < out[who]]
            tri = corners[which]
            np.minimum.at(out, who, to_triangle(points[who], tri[:, 0], tri[:, 1], tri[:, 2]))
    return out


def _spread(distance_mm: np.ndarray, limits) -> dict:
    return {
        "median_mm": round(float(np.median(distance_mm)), 3),
        "mean_mm": round(float(distance_mm.mean()), 3),
        "p90_mm": round(float(np.percentile(distance_mm, 90)), 3),
        "max_mm": round(float(distance_mm.max()), 3),
        "within": {f"{t:g}mm": round(float((distance_mm <= t).mean()), 4) for t in limits},
    }


# ---------------------------------------------------------------- size and volume


def unit(up) -> np.ndarray:
    up = np.asarray(up, float)
    if not np.linalg.norm(up) > 0:
        raise ValueError("the up direction has no length")
    return up / np.linalg.norm(up)


def footprint(flat_mm: np.ndarray) -> list[float]:
    """``[length, width]`` of the smallest rectangle around 2D points."""
    import cv2

    return sorted((float(x) for x in cv2.minAreaRect(flat_mm.astype(np.float32))[1]), reverse=True)


def dimensions(verts: np.ndarray, up) -> dict:
    """Length and width of the smallest box standing on the table, and the height."""
    up = unit(up)
    side = unit(np.cross(up, np.eye(3)[np.argmin(np.abs(up))]))
    flat = np.c_[verts @ side, verts @ np.cross(up, side)] * 1000
    length, width = footprint(flat - flat.mean(axis=0))
    height = float(np.ptp(verts @ up)) * 1000
    return {
        "length_mm": round(length, 2),
        "width_mm": round(width, 2),
        "height_mm": round(height, 2),
    }


def _pieces(edge_of_corner: np.ndarray, faces: int) -> np.ndarray:
    """A label for every triangle; triangles joined through an edge of exactly two share it."""
    order = np.argsort(edge_of_corner, kind="stable")
    _, first, count = np.unique(edge_of_corner[order], return_index=True, return_counts=True)
    first = first[count == 2]
    a, b = order[first] % faces, order[first + 1] % faces
    label = np.arange(faces)
    while (label[a] != label[b]).any():
        low = np.minimum(label[a], label[b])
        np.minimum.at(label, label[a], low)
        np.minimum.at(label, label[b], low)
        while (label != label[label]).any():
            label = label[label]
    return label


def volume(verts: np.ndarray, faces: np.ndarray, up, base: float | None = None) -> dict:
    """Volume between the surface and the table, counted triangle by triangle.

    For a closed mesh this is its exact volume. Below an open edge the sum acts as a vertical
    wall down to ``base`` (height along ``up``; the lowest vertex by default), so a hole in the
    top counts as an empty shaft. No number is given when neighbouring triangles disagree about
    which side is outside. Separate pieces cannot disagree that way, so a piece that counts
    against the rest gives a warning.
    """
    up = unit(up)
    order = np.lexsort(verts.T)
    first = np.r_[False, (verts[order[1:]] != verts[order[:-1]]).any(axis=1)]
    same = np.empty(len(verts), np.int64)
    same[order] = np.cumsum(first)
    f = same[faces]
    real = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])
    faces, f = faces[real], f[real]
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    # Every edge should be walked once in each direction by the triangles that share it.
    _, which = np.unique(edges.min(axis=1) * len(verts) + edges.max(axis=1), return_inverse=True)
    balance = np.bincount(which.ravel(), np.where(edges[:, 0] < edges[:, 1], 1, -1))
    open_edges = int((np.abs(balance) == 1).sum())
    report = {"ml": None, "closed": not balance.any(), "open_edges": open_edges}
    if (np.abs(balance) > 1).any():
        return report | {"reason": "triangles do not agree on the outside"}
    height = verts @ up
    base = float(height[np.unique(faces)].min()) if base is None else base
    a, b, c = (verts[faces[:, k]] for k in range(3))
    floor_area = np.cross(b - a, c - a) @ up / 2
    each = floor_area * (height[faces].mean(axis=1) - base) * 1e6
    total = float(each.sum())
    report["ml"] = round(abs(total), 3)
    piece = np.bincount(_pieces(which.ravel(), len(faces)), each) * (1 if total >= 0 else -1)
    against = piece[piece < -0.0005]
    if len(against):
        report["subtracted"] = {"pieces": len(against), "ml": round(float(-against.sum()), 3)}
        report["warning"] = (
            "separate pieces were subtracted: a hollow space, or faces that point the wrong way"
        )
    return report


def _change(model, reference) -> float | None:
    """Relative error in percent."""
    if model is None or not reference:
        return None
    return round((model / reference - 1) * 100, 2)


def _compare(model: dict, reference: dict, keys) -> dict:
    return {
        "model": model,
        "reference": reference,
        "error_percent": {k: _change(model[k], reference[k]) for k in keys},
    }


# ---------------------------------------------------------------- the two scores


def score_mesh(model, reference, up=(0, 1, 0), limits=LIMITS_MM, count=50_000, seed=0) -> dict:
    """Compare ``(verts, faces)`` in metres with a reference mesh in the same position."""
    accuracy = to_surface(sample(*model, count, seed)[0], *reference, 4 * count) * 1000
    complete = to_surface(sample(*reference, count, seed)[0], *model, 4 * count) * 1000
    result = {
        "version": VERSION,
        "reference_type": "mesh",
        "accuracy": _spread(accuracy, limits),
        "completeness": _spread(complete, limits),
    }
    f_score = {}
    for key, p in result["accuracy"]["within"].items():
        r = result["completeness"]["within"][key]
        f_score[key] = round(2 * p * r / (p + r), 4) if p + r else 0.0
    result["f_score"] = f_score
    result["dimensions"] = _compare(
        dimensions(model[0][np.unique(model[1])], up),
        dimensions(reference[0][np.unique(reference[1])], up),
        ("length_mm", "width_mm", "height_mm"),
    )
    result["volume"] = _compare(volume(*model, up), volume(*reference, up), ("ml",))
    return result


def _seen_size(ref: dr.Reference, depth: np.ndarray, area: np.ndarray) -> dict:
    """Size of the part inside ``area``; the height is its 98th percentile above the sheet."""
    up, _, _ = dr.sheet_plane(ref)
    v, u = np.nonzero(area)
    points = dr.rays(ref.K, np.c_[u, v].astype(float)) * depth[area][:, None]
    top = float(np.percentile(dr.heights(ref, depth)[area], 98)) * 1000
    box = dimensions(points, up)
    return {
        "length_mm": box["length_mm"],
        "width_mm": box["width_mm"],
        "height_mm": round(top, 2),
    }


def score_depth(ref: dr.Reference, verts, faces, move, limits=LIMITS_MM) -> dict:
    """Compare a moved model with an overhead depth image, inside the food mask only."""
    depth = dr.model_depth(ref, verts, faces, move)
    base = dr.score(ref, depth)
    result = {"version": VERSION, "reference_type": "overhead_depth", "heights": base}
    truth, model = dr.heights(ref, ref.depth), dr.heights(ref, depth)
    region = ref.food & np.isfinite(truth)
    both = region & np.isfinite(model)
    if "median_error_mm" not in base:
        return result | {"reason": "the model covers almost none of the food"}
    error = np.abs(model - truth)[both] * 1000
    result["accuracy"] = _spread(error, limits)
    result["completeness"] = {
        "covered": base["coverage"],
        "within": {f"{t:g}mm": round(float((error <= t).sum() / region.sum()), 4) for t in limits},
    }
    result["dimensions"] = _compare(
        _seen_size(ref, depth, both), _seen_size(ref, ref.depth, both), ("height_mm",)
    ) | {"whole_food_reference": _seen_size(ref, ref.depth, region)}
    pixel = ref.depth**2 / (ref.K[0, 0] * ref.K[1, 1])
    ml = base["volume_above_sheet_ml"]
    result["volume"] = {
        "covered_part": _compare({"ml": ml["model"]}, {"ml": ml["reference"]}, ("ml",)),
        "whole_food_reference_ml": round(float((truth * pixel)[region].sum() * 1e6), 1),
    }
    return result


def processing_time(summary: dict) -> dict:
    """Seconds per step from a run's ``summary.json``."""
    steps = {k: float(v) for k, v in (summary.get("timings") or {}).items() if k.endswith("_s")}
    if not steps:
        return {"total_s": None, "reason": "the run saved no times"}
    result = {"total_s": round(sum(steps.values()), 2), "steps": steps}
    if steps.get("sparse_s", 1) < 1:
        result["warning"] = "saved steps were reused, so this is not the full time"
    return result


# ---------------------------------------------------------------- known errors


def dome(radius: float = 0.05, height: float = 0.04, rings: int = 48, around: int = 128):
    """Closed half ellipsoid on the table (y up). Its true volume is ``2/3 pi r^2 h``."""
    tilt = np.linspace(0, np.pi / 2, rings + 1)[1:]
    turn = np.arange(around) * 2 * np.pi / around
    t, a = (x.ravel() for x in np.meshgrid(tilt, turn, indexing="ij"))
    side = np.c_[radius * np.sin(t) * np.cos(a), height * np.cos(t), radius * np.sin(t) * np.sin(a)]
    side[-around:, 1] = 0
    verts = np.r_[[[0, height, 0]], side, [[0, 0, 0]]]
    i, j = np.arange(around), (np.arange(around) + 1) % around
    faces = [np.c_[np.zeros(around, int), 1 + j, 1 + i]]
    for r in range(rings - 1):
        p, q = 1 + r * around, 1 + (r + 1) * around
        faces += [np.c_[p + i, p + j, q + j], np.c_[p + i, q + j, q + i]]
    last = 1 + (rings - 1) * around
    faces.append(np.c_[np.full(around, len(verts) - 1), last + i, last + j])
    return verts, np.concatenate(faces)


def known_errors(verts, faces, up=(0, 1, 0), limits=LIMITS_MM, count=20_000) -> dict:
    """Damage a known model in five measured ways and check that the score reports each one."""
    from ai.textured_ar import vertex_normals

    up = unit(up)
    size = dimensions(verts, up)
    results = {}

    def case(name, put_in, model, checks):
        got = score_mesh(model, (verts, faces), up, limits, count)
        rows = {
            label: {"expected": want, "measured": found, "ok": _near(found, want, slack)}
            for label, (want, found, slack) in checks(got).items()
        }
        results[name] = {
            "put_in": put_in,
            "checks": rows,
            "ok": all(row["ok"] for row in rows.values()),
        }

    whole = volume(verts, faces, up)["ml"] is not None
    case(
        "unchanged",
        "nothing",
        (verts, faces),
        lambda s: {
            "accuracy max mm": (0, s["accuracy"]["max_mm"], 0.05),
            "completeness max mm": (0, s["completeness"]["max_mm"], 0.05),
        },
    )

    def scaled(s):
        rows = {
            f"{k} percent": (5, s["dimensions"]["error_percent"][k], 0.1)
            for k in ("length_mm", "width_mm", "height_mm")
        }
        if whole:
            rows["volume percent"] = (15.76, s["volume"]["error_percent"]["ml"], 0.1)
        return rows

    case("too large", "5 % larger", (verts * 1.05, faces), scaled)
    case(
        "taller",
        "10 % taller only",
        (verts + 0.1 * ((verts @ up) - (verts @ up).min())[:, None] * up, faces),
        lambda s: (
            {
                "height_mm percent": (10, s["dimensions"]["error_percent"]["height_mm"], 0.1),
                "length_mm percent": (0, s["dimensions"]["error_percent"]["length_mm"], 0.1),
            }
            | ({"volume percent": (10, s["volume"]["error_percent"]["ml"], 0.1)} if whole else {})
        ),
    )

    # A shift is never farther from the surface than itself, and shows fully on level parts.
    shift, swell = 3.0, 2.0
    case(
        "moved",
        f"{shift:g} mm up",
        (verts + up * shift / 1000, faces),
        lambda s: {
            "accuracy max mm": (shift, s["accuracy"]["max_mm"], 0.1),
            "height_mm percent": (0, s["dimensions"]["error_percent"]["height_mm"], 0.1),
        },
    )

    # Growing a shape by a fixed distance puts almost all of its surface at that distance.
    grown = verts + vertex_normals(verts, faces) * swell / 1000
    case(
        "swollen",
        f"{swell:g} mm thicker on every side",
        (grown, faces),
        lambda s: {
            "accuracy median mm": (swell, s["accuracy"]["median_mm"], 0.1),
            "completeness median mm": (swell, s["completeness"]["median_mm"], 0.1),
        },
    )

    # Cut away everything on one side and compare with the area that really went missing.
    side = unit(np.cross(up, np.eye(3)[np.argmin(np.abs(up))]))
    a, b, c = (verts[faces[:, k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    along = verts[faces].mean(axis=1) @ side
    kept = along < np.quantile(verts @ side, 0.75)
    left = float(area[kept].sum() / area.sum())
    edge = limits[0] / (size["width_mm"] / 2)
    case(
        "part missing",
        f"{(1 - left) * 100:.1f} % of the surface removed",
        (verts, faces[kept]),
        lambda s: {
            "accuracy max mm": (0, s["accuracy"]["max_mm"], 0.05),
            f"complete within {limits[0]:g} mm": (
                round(left, 4),
                s["completeness"]["within"][f"{limits[0]:g}mm"],
                round(edge, 4),
            ),
        },
    )
    return {
        "version": VERSION,
        "size": size,
        "volume": volume(verts, faces, up),
        "cases": results,
        "ok": all(r["ok"] for r in results.values()),
    }


def _near(found, want, slack) -> bool:
    return found is not None and abs(found - want) <= slack
