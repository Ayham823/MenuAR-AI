"""Realism layer of ``colmap-surface-v2``: closed holes, honest side walls, PBR maps.

What v1 got wrong on real food (Nutrition5k bread, 14 photos):

* every small hole in the fused top surface got a wall straight down to the table (a pit);
* side walls were also dropped from UV seams, because seams look like open edges once
  vertices are split per chart (hidden walls inside the food, non-manifold edges);
* the side walls had no texture of their own (one rim colour streak to the floor).

Here: interior holes are closed before UV unwrapping (so photos texture the patch), walls are
built only from the welded outer boundary and get their own strip of the texture, and two
material maps are baked into one ``ORM`` image (glTF convention: R ambient occlusion,
G roughness, B metallic = 0):

* **occlusion**: sky visibility of every texel against the model itself and the table plane,
  from 64 orthographic depth renders (geometry only, no photo);
* **roughness**: from how much a texel's brightness changes between the photos that see it
  (view-dependent highlights mean a glossier surface). A heuristic, reported as such.

The unphotographed walls are coloured from the rim above them, darkened by their occlusion.
They are invented geometry and stay counted as ``unobserved_side_wall_faces``.
"""

from __future__ import annotations

import numpy as np

WALL_BAND = 40 / 2048  # fraction of the texture height reserved for the side-wall strip
ORM_SIZE = 1024
WALL_ROUGHNESS = 0.9
ROUGHNESS_RANGE = (0.55, 0.92)


# ---------------------------------------------------------------- topology


def _directed_boundary(faces: np.ndarray) -> np.ndarray:
    """Directed edges (a -> b as in their face) whose undirected edge has only one face."""
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    key = np.sort(edges, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    return edges[counts[inverse.ravel()] == 1]


def boundary_chains(edges: np.ndarray) -> list[list[int]]:
    """Order directed boundary edges into chains of vertices; a closed loop repeats its first
    vertex at the end. Deterministic: starts from the smallest unused edge."""
    outgoing: dict[int, list[int]] = {}
    for a, b in sorted(map(tuple, edges.tolist())):
        outgoing.setdefault(a, []).append(b)
    incoming = {int(b) for b in edges[:, 1]}
    used: set[tuple[int, int]] = set()
    chains = []
    # open chains first (start where nothing comes in), then loops
    starts = [a for a in sorted(outgoing) if a not in incoming] + sorted(outgoing)
    for start in starts:
        while any((start, b) not in used for b in outgoing.get(start, [])):
            chain, current = [start], start
            while True:
                nxt = next((b for b in outgoing.get(current, []) if (current, b) not in used), None)
                if nxt is None:
                    break
                used.add((current, nxt))
                chain.append(nxt)
                current = nxt
                if current == start:
                    break
            chains.append(chain)
    return chains


def weld(positions: np.ndarray) -> np.ndarray:
    """Index of the unique position of every vertex (UV seams split equal positions)."""
    _, index = np.unique(positions, axis=0, return_inverse=True)
    return index.ravel()


def fill_holes(verts: np.ndarray, faces: np.ndarray, max_fraction: float = 0.3):
    """Close interior holes of a welded mesh with a fan around the hole's centre.

    Per connected part, the boundary loop with the largest extent is its outline and stays
    open (it becomes the side wall later); every other closed loop smaller than
    ``max_fraction`` of the outline is filled. Returns (verts, faces, report).
    """
    from ai.surface import components

    loops = [c for c in boundary_chains(_directed_boundary(faces)) if c[0] == c[-1]]
    labels = components(verts, faces)
    span = [float(np.ptp(verts[c], axis=0).max()) for c in loops]
    outline: dict[int, float] = {}
    for loop, s in zip(loops, span, strict=True):
        part = int(labels[loop[0]])
        outline[part] = max(outline.get(part, 0.0), s)
    new_verts, new_faces, filled, left = [], [], 0, 0
    for loop, s in zip(loops, span, strict=True):
        part = int(labels[loop[0]])
        if s >= outline[part] or s > max_fraction * outline[part]:
            left += int(s < outline[part])
            continue
        ring = loop[:-1]
        centre = len(verts) + len(new_verts)
        new_verts.append(verts[ring].mean(axis=0))
        for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
            new_faces.append((b, a, centre))  # b -> a: matches the winding of the face on a -> b
        filled += 1
    report = {"holes_filled": filled, "holes_left_open": left, "fill_faces": len(new_faces)}
    if not new_verts:
        return verts, faces, report
    return (
        np.concatenate([verts, np.asarray(new_verts)]),
        np.concatenate([faces, np.asarray(new_faces, np.int64)]),
        report,
    )


def surface_report(positions: np.ndarray, faces: np.ndarray) -> dict:
    """Open and non-manifold edges after welding UV seams (what a viewer actually renders)."""
    w = weld(positions)[faces]
    key = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), axis=1)
    _, counts = np.unique(key, axis=0, return_counts=True)
    loops = [c for c in boundary_chains(_directed_boundary(w)) if c[0] == c[-1]]
    return {
        "open_edges": int((counts == 1).sum()),
        "non_manifold_edges": int((counts > 2).sum()),
        "boundary_loops": len(loops),
    }


# ---------------------------------------------------------------- side walls


def fit_to_band(uvs: np.ndarray, band: float = WALL_BAND) -> np.ndarray:
    """Move an atlas (v in [0, 1]) above the wall strip at the bottom of the texture."""
    out = uvs.copy()
    out[:, 1] = band + out[:, 1] * (1 - band)
    return out


def smooth_outline(positions, chains, rep, weld_ids, iterations: int = 20):
    """Taubin-smooth the closed outline loops (along the loop only), moving every split copy of a
    vertex together; removes the voxel saw-tooth of the cut edge without shrinking it."""
    out = positions.copy()
    for chain in chains:
        if chain[0] != chain[-1] or len(chain) < 8:
            continue
        ring = np.asarray(chain[:-1])
        xz = out[rep[ring]]
        for _ in range(iterations):
            for factor in (0.5, -0.53):
                xz = xz + factor * ((np.roll(xz, 1, 0) + np.roll(xz, -1, 0)) / 2 - xz)
        moved = np.zeros((weld_ids.max() + 1, 3))
        moved[ring] = xz
        on = np.isin(weld_ids, ring)
        out[on] = moved[weld_ids[on]]
    return out


def walls_with_band(positions, faces, uvs, min_height: float, size: int, band: float = WALL_BAND):
    """Walls from the welded outer boundary straight down to the floor (Y = 0).

    Each wall gets its own vertices whose UVs lie in the strip ``v < band`` (u = arc length
    along the boundary), so walls can be shaded top to bottom. ``source_uv`` says, for every
    output vertex, where on the photo texture its colour comes from (the rim above a wall).
    Returns (positions, faces, uvs, source_uv, wall_face_mask).
    """
    w = weld(positions)
    rep = np.zeros(w.max() + 1, np.int64)
    rep[w] = np.arange(len(w))
    edges = _directed_boundary(w[faces])
    high = (positions[rep[edges], 1] > min_height).any(axis=1)
    chains = boundary_chains(edges[high])
    if not chains:
        return positions, faces, uvs, uvs.copy(), np.zeros(len(faces), bool)
    positions = smooth_outline(positions, boundary_chains(edges), rep, w)
    lengths = [np.linalg.norm(np.diff(positions[rep[c]], axis=0), axis=1) for c in chains]
    gap = 4 / size
    total = sum(float(seg.sum()) for seg in lengths)
    usable = 1 - 2 * gap - gap * len(chains)
    top_v, bottom_v = band - 2 / size, 2 / size
    pos, uv, src, new_faces = [], [], [], []
    base, u0 = len(positions), gap
    for chain, seg in zip(chains, lengths, strict=True):
        s = np.concatenate([[0.0], np.cumsum(seg)]) / max(total, 1e-12) * usable + u0
        start = base + len(pos)
        for vertex, u in zip(chain, s, strict=True):
            top = positions[rep[vertex]]
            pos += [top, top * [1, 0, 1]]
            uv += [(u, top_v), (u, bottom_v)]
            src += [uvs[rep[vertex]]] * 2
        for i in range(len(chain) - 1):
            ta, ba, tb, bb = start + 2 * i, start + 2 * i + 1, start + 2 * i + 2, start + 2 * i + 3
            new_faces += [(tb, ta, ba), (tb, ba, bb)]
        u0 = s[-1] + gap
    wall = np.zeros(len(faces) + len(new_faces), bool)
    wall[len(faces) :] = True
    return (
        np.concatenate([positions, np.asarray(pos)]),
        np.concatenate([faces, np.asarray(new_faces, np.int64)]),
        np.concatenate([uvs, np.asarray(uv)]),
        np.concatenate([uvs, np.asarray(src)]),
        wall,
    )


# ---------------------------------------------------------------- material maps


def _fibonacci_sphere(count: int) -> np.ndarray:
    i = np.arange(count) + 0.5
    y = 1 - 2 * i / count
    r = np.sqrt(1 - y * y)
    phi = np.pi * (3 - np.sqrt(5)) * i
    return np.stack([r * np.cos(phi), y, r * np.sin(phi)], -1)


def _ortho_depth(positions, faces, d: np.ndarray, res: int):
    """Depth (distance below a light at +infinity along ``d``) of the nearest surface per pixel,
    as the farthest corner of the nearest triangle, dilated 3x3; +inf where nothing is."""
    import cv2

    from ai.surface import _raster_ids

    e1 = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    flat = np.stack([positions @ e1, positions @ e2], -1)
    low = flat.min(axis=0)
    scale = (res - 3) / max(float(np.ptp(flat, axis=0).max()), 1e-12)
    pix = (flat - low) * scale + 1
    depth = -(positions @ d)
    order = np.argsort(-depth[faces].mean(axis=1))
    ids = _raster_ids(pix[faces], order, (res, res))
    deepest = depth[faces].max(axis=1)
    zb = np.where(ids >= 0, deepest[np.maximum(ids, 0)], -np.inf).astype(np.float32)
    zb = cv2.dilate(zb, np.ones((3, 3), np.uint8))
    zb[np.isneginf(zb)] = np.inf
    return zb, e1, e2, low, scale


def ambient_occlusion(positions, faces, uvs, size: int = ORM_SIZE, count: int = 128, res=768):
    """Per-texel sky visibility in [0, 1] (1 = open sky) with the table plane Y = 0 as
    occluder: cosine-weighted visibility over the upper half of ``count`` sphere directions,
    divided by the full cosine lobe. Winding is not trusted; the brighter side is outside."""
    from ai.surface import push_pull, texels

    rows, cols, tri, world = texels(faces, uvs, positions, size)
    p = positions[faces]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    n = n[tri]
    eps = 1.5 * float(np.ptp(positions, axis=0).max()) / 288
    dirs = _fibonacci_sphere(count)
    num = np.zeros((2, len(tri)), np.float32)
    den = np.zeros((2, len(tri)), np.float32)
    for d in dirs:
        cos = n @ d
        lobe = np.stack([np.maximum(cos, 0), np.maximum(-cos, 0)])
        den += lobe
        if d[1] <= 0:
            continue
        zb, e1, e2, low, scale = _ortho_depth(positions, faces, d, res)
        px = np.round((np.stack([world @ e1, world @ e2], -1) - low) * scale + 1).astype(int)
        px = np.clip(px, 0, res - 1)
        visible = -(world @ d) <= zb[px[:, 1], px[:, 0]] + eps
        num += lobe * visible
    ao = np.max(num / np.maximum(den, 1e-6), axis=0)
    image = np.zeros((size, size), np.float32)
    known = np.zeros((size, size), np.uint8)
    image[rows, cols] = ao
    known[rows, cols] = 1
    filled = push_pull((image * 255).astype(np.uint8)[..., None].repeat(3, -1), known)
    return filled[..., 0].astype(np.float32) / 255, {"rows": rows, "cols": cols, "tri": tri}


def view_spread(views, verts, faces, uvs, size: int = ORM_SIZE) -> tuple[np.ndarray, np.ndarray]:
    """Relative brightness spread (std / mean) of each texel across the photos that see it
    head-on enough (cos > 0.3), after matching each photo's median brightness. Returns the
    spread image and the mask of texels seen at least twice."""
    import cv2

    from ai.surface import _sample, texels, zbuffer

    rows, cols, tri, world = texels(faces, uvs, verts, size)
    p = verts[faces]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n = (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20))[tri]
    s1 = np.zeros(len(tri))
    s2 = np.zeros(len(tri))
    seen = np.zeros(len(tri))
    lum = []
    for view in views:
        zb = zbuffer(view, verts, faces)
        h, w = zb.shape
        uv, z = view.project(world)
        ui, vi = np.round(uv[:, 0]).astype(int), np.round(uv[:, 1]).astype(int)
        inside = (ui >= 1) & (ui < w - 1) & (vi >= 1) & (vi < h - 1) & (z > 0)
        ok = np.zeros(len(tri), bool)
        front = zb[vi[inside], ui[inside]]
        ok[inside] = (front > 0) & (z[inside] <= front * 1.002)
        ray = view.centre - world
        cos = np.abs((n * ray).sum(axis=1)) / np.maximum(np.linalg.norm(ray, axis=1), 1e-12)
        ok &= cos > 0.3
        grey = cv2.cvtColor(view.image, cv2.COLOR_RGB2GRAY)
        y = np.zeros(len(tri))
        y[ok] = _sample(np.repeat(grey[..., None], 3, -1), uv[ok])[:, 0]
        lum.append((ok, y))
    ref = np.median([np.median(y[ok]) for ok, y in lum if ok.any()])
    for ok, y in lum:
        if ok.sum() < 100:
            continue
        g = ref / max(float(np.median(y[ok])), 1.0)
        s1[ok] += y[ok] * g
        s2[ok] += (y[ok] * g) ** 2
        seen[ok] += 1
    mean = s1 / np.maximum(seen, 1)
    std = np.sqrt(np.maximum(s2 / np.maximum(seen, 1) - mean**2, 0))
    spread = np.where(seen >= 2, std / (mean + 8), np.nan)
    image = np.full((size, size), np.nan, np.float32)
    image[rows, cols] = spread
    return image, np.isfinite(image)


def roughness_from_spread(spread: np.ndarray, known: np.ndarray) -> tuple[np.ndarray, dict]:
    """Glossier where the brightness spread is well above the surface's typical spread.
    Linear map of (spread - median) / (p95 - median) onto ``ROUGHNESS_RANGE`` (high to low)."""
    import cv2

    lo, hi = ROUGHNESS_RANGE
    values = spread[known]
    if len(values) < 100:
        return np.full(spread.shape, hi, np.float32), {"method": "constant"}
    med, p95 = np.percentile(values, [50, 95])
    t = np.clip((np.nan_to_num(spread, nan=med) - med) / max(p95 - med, 1e-6), 0, 1)
    rough = (hi - t * (hi - lo)).astype(np.float32)
    rough = cv2.GaussianBlur(rough, (0, 0), 2.0)
    rough[~known] = hi
    return rough, {
        "method": "cross-photo brightness spread (heuristic)",
        "spread_median": round(float(med), 4),
        "spread_p95": round(float(p95), 4),
        "roughness_range": [lo, hi],
    }


def paint_walls(texture, faces, uvs, source_uv, positions, wall_faces, ao) -> int:
    """Colour the wall strip: rim colour from ``source_uv``, times the wall's own occlusion.
    Modifies ``texture`` in place and returns the number of texels painted."""
    from ai.surface import _sample, texels

    size = texture.shape[0]
    ids = np.flatnonzero(wall_faces)
    if not len(ids):
        return 0
    rows, cols, tri, _, bary = texels(faces[ids], uvs, positions, size, return_bary=True)
    src = (source_uv[faces[ids][tri]] * bary[..., None]).sum(axis=1)
    pix = np.stack([src[:, 0] * size - 0.5, (1 - src[:, 1]) * size - 0.5], -1)
    colour = _sample(texture, pix)
    a = ao.shape[0]
    occ = ao[np.clip(rows * a // size, 0, a - 1), np.clip(cols * a // size, 0, a - 1)]
    strip = np.zeros(texture.shape, np.float32)
    strip[rows, cols] = colour * (0.5 + 0.5 * occ[:, None])
    # blur along the outline (u) only: the rim colour is one pixel row stretched to the floor,
    # so its noise shows as vertical streaks
    import cv2

    top = rows.min()
    soft = cv2.GaussianBlur(strip[top:], (0, 0), sigmaX=4, sigmaY=0.1)
    weight = cv2.GaussianBlur(
        (strip[top:].sum(axis=2) > 0).astype(np.float32), (0, 0), sigmaX=4, sigmaY=0.1
    )
    soft /= np.maximum(weight, 1e-6)[..., None]
    texture[rows, cols] = np.clip(soft[rows - top, cols], 0, 255).astype(np.uint8)
    return int(len(rows))


def orm(ao: np.ndarray, roughness: np.ndarray, wall_mask: np.ndarray | None = None) -> np.ndarray:
    """glTF occlusion/roughness/metallic image (uint8 RGB)."""
    rough = roughness.copy()
    if wall_mask is not None:
        rough[wall_mask] = WALL_ROUGHNESS
    out = np.zeros(ao.shape + (3,), np.uint8)
    out[..., 0] = np.clip(ao * 255, 0, 255)
    out[..., 1] = np.clip(rough * 255, 0, 255)
    return out
