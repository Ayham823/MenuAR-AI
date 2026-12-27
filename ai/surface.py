"""CPU surface reconstruction for real food: photos -> poses -> depth -> surface -> texture.

Version ``colmap-surface-v1``. Every stage is deterministic on one thread and needs only the
``engines`` dependency group (pycolmap, numpy, OpenCV, scikit-image, scipy, xatlas,
fast-simplification).

1. Poses: pycolmap incremental SfM with the ``colmap-sparse-v1`` SIFT recipe (one thread,
   fixed seed), undistorted to pinhole cameras.
2. Depth: plane-sweep multi-view stereo (zero-mean NCC, best-2-of-4 neighbours, sub-plane
   refinement), a cross-view geometric check and removal of depths at holes and jumps.
3. Surface: truncated signed distance fusion and marching cubes only where voxels were
   observed; the dish is the part framed in most photos, plate-rim and mat strips that are not
   connected to it are dropped; light Taubin smoothing and decimation.
4. Texture: UV atlas (xatlas); each texel is coloured from the photos that see it best
   (z-buffer visibility, angle and distance weights, per-photo exposure gains), gaps filled.
5. Placement: up is the camera orbit axis (or the dominant surface normal for short arcs),
   the dish rests on Y=0; unphotographed sides are closed straight down to the table and
   counted. Real size only from a printed ArUco marker (``scale_from_marker``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

VERSION = "colmap-surface-v1"
VERSION_V2 = "colmap-surface-v2"


@dataclass
class View:
    name: str
    image: np.ndarray  # HxWx3 uint8 RGB, undistorted
    K: np.ndarray  # 3x3
    R: np.ndarray  # world->camera rotation
    t: np.ndarray  # world->camera translation
    point_ids: set = field(default_factory=set)

    @property
    def centre(self) -> np.ndarray:
        return -self.R.T @ self.t

    def project(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        cam = points @ self.R.T + self.t
        z = cam[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            uv = (cam @ self.K.T)[:, :2] / z[:, None]
        return uv, z


@dataclass
class Options:
    threads: int = 1
    seed: int = 42
    sift_max_features: int = 2048
    max_image_size: int = 1600
    camera_mode: str = "SINGLE"  # SINGLE (one phone) or PER_FOLDER (one subfolder per camera)
    mvs_width: int = 800
    neighbours: int = 4
    planes: int = 160
    ncc_window: int = 9
    min_ncc: float = 0.55
    min_consistent: int = 2
    voxels: int = 288
    trunc_voxels: float = 3.0
    target_faces: int = 120_000
    texture_size: int = 2048
    texture_width: int = 1600
    close_sides: bool = True
    # v2 realism layer (ai.surface_realism): holes closed, walls from the welded outline with
    # their own texture strip, occlusion + roughness maps. False reproduces v1 byte for byte.
    realism: bool = False

    @classmethod
    def preset(cls, version: str, **changes) -> Options:
        """``v1`` (colmap-surface-v1, kept replayable) or ``v2`` (colmap-surface-v2)."""
        if version not in ("v1", "v2"):
            raise ValueError("version must be v1 or v2")
        return cls(realism=version == "v2", **changes)

    @property
    def version(self) -> str:
        return VERSION_V2 if self.realism else VERSION

    def as_dict(self) -> dict:
        return dict(self.__dict__)


# ---------------------------------------------------------------- 1. poses


def sparse(images: Path, work: Path, options: Options) -> dict:
    """Run SfM with one thread and return a summary; writes ``sparse/<k>`` and ``database.db``."""
    import pycolmap

    work.mkdir(parents=True, exist_ok=True)
    database = work / "database.db"
    extraction = pycolmap.FeatureExtractionOptions()
    extraction.max_image_size = options.max_image_size
    extraction.num_threads = options.threads
    extraction.use_gpu = False
    extraction.sift.max_num_features = options.sift_max_features
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    pycolmap.set_random_seed(options.seed)
    pycolmap.extract_features(
        database,
        images,
        camera_mode=getattr(pycolmap.CameraMode, options.camera_mode),
        reader_options=reader,
        extraction_options=extraction,
        device=pycolmap.Device.cpu,
    )
    pycolmap.match_exhaustive(
        database,
        matching_options=pycolmap.FeatureMatchingOptions(
            num_threads=options.threads, use_gpu=False
        ),
        device=pycolmap.Device.cpu,
    )
    maps = pycolmap.incremental_mapping(
        database,
        images,
        work / "sparse",
        options=pycolmap.IncrementalPipelineOptions(
            num_threads=options.threads,
            ba_use_gpu=False,
            random_seed=options.seed,
            min_model_size=3,
        ),
    )
    models = []
    for key, rec in maps.items():
        models.append(
            {
                "id": key,
                "registered": rec.num_reg_images(),
                "points": rec.num_points3D(),
                "mean_reprojection_px": round(rec.compute_mean_reprojection_error(), 5),
            }
        )
    if not models:
        return {"models": [], "best": None}
    best = max(models, key=lambda m: (m["registered"], m["points"]))
    return {"models": models, "best": best["id"]}


def undistorted_views(images: Path, work: Path, model_id: int, width: int) -> tuple[list, dict]:
    """Undistort the chosen model to pinhole cameras and load views at ``width`` pixels."""
    import cv2
    import pycolmap

    dense = work / "undistorted"
    if not (dense / "sparse").exists():
        pycolmap.undistort_images(dense, work / "sparse" / str(model_id), images)
    rec = pycolmap.Reconstruction(dense / "sparse")
    views = []
    for image_id in sorted(rec.images, key=lambda i: rec.images[i].name):
        img = rec.images[image_id]
        cam = rec.cameras[img.camera_id]
        bgr = cv2.imread(str(dense / "images" / img.name), cv2.IMREAD_COLOR)
        s = width / bgr.shape[1]
        bgr = cv2.resize(bgr, (width, round(bgr.shape[0] * s)), interpolation=cv2.INTER_AREA)
        fx, fy, cx, cy = cam.params[:4]
        K = np.array(
            [[fx * s, 0, (cx + 0.5) * s - 0.5], [0, fy * s, (cy + 0.5) * s - 0.5], [0, 0, 1]]
        )
        pose = img.cam_from_world()
        matrix = np.asarray(pose.matrix())
        ids = {p.point3D_id for p in img.points2D if p.has_point3D()}
        views.append(
            View(
                img.name, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), K, matrix[:, :3], matrix[:, 3], ids
            )
        )
    points = np.array([p.xyz for p in rec.points3D.values()])
    colors = np.array([p.color for p in rec.points3D.values()])
    ids = np.array(list(rec.points3D.keys()))
    return views, {"xyz": points, "rgb": colors, "ids": ids}


# ---------------------------------------------------------------- 2. depth


def choose_neighbours(views: list[View], count: int) -> list[list[int]]:
    """Neighbours share sparse points and see them from a useful angle (2-40 degrees)."""
    result = []
    for r, ref in enumerate(views):
        scored = []
        for s, src in enumerate(views):
            if s == r:
                continue
            shared = len(ref.point_ids & src.point_ids)
            base = np.linalg.norm(ref.centre - src.centre)
            scored.append((shared * min(1.0, base + 1e-9), s, shared))
        scored.sort(reverse=True)
        result.append([s for score, s, shared in scored[:count] if shared >= 20])
    return result


def _ncc(ref: np.ndarray, warped: np.ndarray, valid: np.ndarray, window: int) -> np.ndarray:
    import cv2

    k = (window, window)
    mr = cv2.boxFilter(ref, -1, k)
    mw = cv2.boxFilter(warped, -1, k)
    vr = cv2.boxFilter(ref * ref, -1, k) - mr * mr
    vw = cv2.boxFilter(warped * warped, -1, k) - mw * mw
    cov = cv2.boxFilter(ref * warped, -1, k) - mr * mw
    ncc = cov / np.sqrt(np.maximum(vr * vw, 1e-10))
    ok = (vr > 2e-5) & (vw > 2e-5) & (cv2.boxFilter(valid, -1, k) > 0.999)
    return np.where(ok, ncc, -1.0).astype(np.float32)


def depth_map(views, r, neighbours, near, far, options: Options):
    """Fronto-parallel plane sweep in inverse depth; returns depth and best NCC per pixel."""
    import cv2

    ref = views[r]
    h, w = ref.image.shape[:2]
    gray = {
        i: cv2.cvtColor(views[i].image, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        for i in [r, *neighbours]
    }
    inv = np.linspace(1 / near, 1 / far, options.planes)
    n = np.array([0.0, 0.0, 1.0])
    costs = np.empty((options.planes, h, w), np.float32)
    ones = {s: np.ones(gray[s].shape, np.float32) for s in neighbours}
    Kr_inv = np.linalg.inv(ref.K)
    for p, invd in enumerate(inv):
        d = 1 / invd
        scores = []
        for s in neighbours:
            src = views[s]
            R_rel = src.R @ ref.R.T
            t_rel = src.t - R_rel @ ref.t
            H = src.K @ (R_rel + np.outer(t_rel, n) / d) @ Kr_inv
            flags = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
            warped = cv2.warpPerspective(gray[s], H, (w, h), flags=flags)
            valid = cv2.warpPerspective(ones[s], H, (w, h), flags=flags)
            scores.append(_ncc(gray[r], warped, valid, options.ncc_window))
        scores = np.sort(np.stack(scores), axis=0)[::-1]
        top = max(1, min(2, len(scores)))
        costs[p] = 1 - scores[:top].mean(axis=0)
    best = np.argmin(costs, axis=0)
    rows, cols = np.indices(best.shape)
    c0 = costs[best, rows, cols]
    lo = costs[np.clip(best - 1, 0, options.planes - 1), rows, cols]
    hi = costs[np.clip(best + 1, 0, options.planes - 1), rows, cols]
    denom = lo - 2 * c0 + hi
    offset = np.where(denom > 1e-6, 0.5 * (lo - hi) / np.maximum(denom, 1e-6), 0)
    offset = np.clip(offset, -0.5, 0.5)
    step = inv[1] - inv[0]
    invd = inv[best] + offset * step
    depth = (1 / invd).astype(np.float32)
    ncc = 1 - c0
    edge = (best == 0) | (best == options.planes - 1)
    depth[(ncc < options.min_ncc) | edge] = 0
    depth = cv2.medianBlur(depth, 5)
    return depth, ncc


def backproject(view: View, depth: np.ndarray) -> np.ndarray:
    h, w = depth.shape
    u, v = np.meshgrid(np.arange(w), np.arange(h))
    rays = np.stack([u, v, np.ones_like(u)], -1).reshape(-1, 3) @ np.linalg.inv(view.K).T
    cam = rays * depth.reshape(-1, 1)
    return (cam - view.t) @ view.R


def drop_edges(depth: np.ndarray, jump: float = 0.02, radius: int = 2) -> np.ndarray:
    """Remove depths next to holes or depth jumps: they smear into 'curtains' when fused."""
    import cv2

    k = np.ones((2 * radius + 1, 2 * radius + 1), np.uint8)
    valid = (depth > 0).astype(np.uint8)
    big = np.where(depth > 0, depth, 0).astype(np.float32)
    small = np.where(depth > 0, depth, np.float32(1e30)).astype(np.float32)
    span = cv2.dilate(big, k) - cv2.erode(small, k)
    ok = (cv2.erode(valid, k) > 0) & (span < jump * np.maximum(depth, 1e-9))
    return np.where(ok, depth, 0).astype(np.float32)


def consistent(views, depths, neighbours, options: Options) -> list[np.ndarray]:
    """Keep depths that at least ``min_consistent`` neighbours confirm (1 px, 1% depth)."""
    filtered = []
    for r, ref in enumerate(views):
        depth = depths[r]
        h, w = depth.shape
        world = backproject(ref, depth)
        votes = np.zeros(h * w, np.int32)
        for s in neighbours[r]:
            src = views[s]
            uv, z = src.project(world)
            ui, vi = np.round(uv[:, 0]).astype(int), np.round(uv[:, 1]).astype(int)
            inside = (ui >= 0) & (ui < w) & (vi >= 0) & (vi < h) & (z > 0)
            ds = np.zeros(h * w, np.float32)
            ds[inside] = depths[s][vi[inside], ui[inside]]
            ok = inside & (ds > 0) & (np.abs(ds - z) < 0.01 * z)
            votes += ok
        keep = (votes >= options.min_consistent) & (depth.reshape(-1) > 0)
        filtered.append(drop_edges(np.where(keep.reshape(h, w), depth, 0).astype(np.float32)))
    return filtered


# ---------------------------------------------------------------- 3. placement and surface


def look_at(views: list[View]) -> np.ndarray:
    """Point closest (least squares) to every optical axis: what the photographer aimed at."""
    A, b = np.zeros((3, 3)), np.zeros(3)
    for view in views:
        d = view.R[2]
        P = np.eye(3) - np.outer(d, d)
        A += P
        b += P @ view.centre
    return np.linalg.solve(A, b)


def fit_plane(points: np.ndarray, threshold: float, seed: int = 0, iterations: int = 1500):
    rng = np.random.default_rng(seed)
    best, best_count = None, -1
    for _ in range(iterations):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        normal = np.cross(b - a, c - a)
        norm = np.linalg.norm(normal)
        if norm < 1e-12:
            continue
        normal /= norm
        count = int((np.abs((points - a) @ normal) < threshold).sum())
        if count > best_count:
            best, best_count = (normal, a), count
    normal, a = best
    inliers = np.abs((points - a) @ normal) < threshold
    centroid = points[inliers].mean(axis=0)
    _, _, vt = np.linalg.svd(points[inliers] - centroid, full_matrices=False)
    return vt[2], centroid, float(inliers.mean())


def up_direction(views: list[View], points: np.ndarray, target: np.ndarray, seed: int) -> dict:
    """Up = normal of the circle the cameras move on when they orbit the dish (>= 25 degrees of
    arc and a well-conditioned plane); otherwise the normal of the dominant surface plane.
    The sign always points from the dish towards the cameras."""
    centres = np.array([v.centre for v in views])
    rays = (centres - target) / np.linalg.norm(centres - target, axis=1, keepdims=True)
    spread = np.degrees(np.arccos(np.clip(rays @ rays.T, -1, 1))).max()
    _, s, vt = np.linalg.svd(centres - centres.mean(axis=0), full_matrices=False)
    scene = np.linalg.norm(np.percentile(points, 99, axis=0) - np.percentile(points, 1, axis=0))
    if spread >= 25 and s[1] > 0.25 * s[0] and s[2] < 0.5 * s[1]:
        up, method = vt[2], "camera_orbit"
    else:
        sample = points[:: max(1, len(points) // 200_000)]
        up, _, _ = fit_plane(sample, scene * 0.004, seed)
        method = "dominant_plane"
    if (centres.mean(axis=0) - target) @ up < 0:
        up = -up
    return {"up": up, "method": method, "camera_arc_deg": round(float(spread), 1)}


def frame(up: np.ndarray) -> np.ndarray:
    """Rotation whose rows are the new X, Y (=up) and Z axes."""
    x = np.cross(up, [0.0, 0, 1])
    if np.linalg.norm(x) < 0.1:
        x = np.cross(up, [1.0, 0, 0])
    x /= np.linalg.norm(x)
    return np.stack([x, up, np.cross(x, up)])


def common_region(views: list[View], points: np.ndarray, fraction: float = 0.6) -> np.ndarray:
    """Mask of points inside at least ``fraction`` of the view frustums (the subject is framed
    in nearly every photo, the background only in some)."""
    count = np.zeros(len(points), np.int32)
    for view in views:
        h, w = view.image.shape[:2]
        uv, z = view.project(points)
        count += (z > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    return count >= fraction * len(views)


def tsdf(views, depths, low, high, options: Options):
    """Fuse depth maps into a truncated signed distance grid; returns (sdf, weight, origin, size)."""
    extent = high - low
    size = float(extent.max() / options.voxels)
    dims = np.ceil(extent / size).astype(int) + 1
    grid = np.stack(np.meshgrid(*[np.arange(d) for d in dims], indexing="ij"), -1)
    centres = (grid.reshape(-1, 3) * size + low).astype(np.float32)
    trunc = options.trunc_voxels * size
    sdf = np.zeros(len(centres), np.float32)
    weight = np.zeros(len(centres), np.float32)
    for view, depth in zip(views, depths, strict=True):
        h, w = depth.shape
        uv, z = view.project(centres)
        ui, vi = np.round(uv[:, 0]).astype(np.int64), np.round(uv[:, 1]).astype(np.int64)
        inside = (ui >= 0) & (ui < w) & (vi >= 0) & (vi < h) & (z > 0)
        d = np.zeros(len(centres), np.float32)
        d[inside] = depth[vi[inside], ui[inside]]
        dist = d - z
        use = inside & (d > 0) & (dist > -trunc)
        value = np.clip(dist / trunc, -1, 1)
        sdf[use] = (sdf[use] * weight[use] + value[use]) / (weight[use] + 1)
        weight[use] += 1
    return sdf.reshape(dims), weight.reshape(dims), low, size


def surface_mesh(sdf, weight, origin, size, min_weight: float = 2):
    from scipy.ndimage import minimum_filter
    from skimage.measure import marching_cubes

    # mesh a cube only where its whole 3x3x3 neighbourhood was observed (whatever corner
    # convention marching cubes uses); otherwise the jump from the last truncated voxel behind
    # a surface to an unobserved voxel makes a false second layer under every surface
    observed = weight >= min_weight
    cubes = minimum_filter(observed.astype(np.uint8), size=3) > 0
    volume = np.where(observed, sdf, 1.0)
    verts, faces, _, _ = marching_cubes(volume, 0.0, mask=cubes, allow_degenerate=False)
    # the faces of the fusion box itself are not surfaces
    border = ((verts < 2) | (verts > np.array(volume.shape) - 3)).any(axis=1)
    faces = faces[~border[faces].any(axis=1)]
    return verts * size + origin, faces.astype(np.int64)


def components(verts, faces):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    n = len(verts)
    graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
    return connected_components(graph, directed=False)[1]


def keep_main(verts, faces, keep_fraction: float = 0.05):
    """Drop floating fragments: keep connected parts with >= keep_fraction of the largest."""
    labels = components(verts, faces)[faces[:, 0]]
    sizes = np.bincount(labels)
    keep = np.isin(labels, np.flatnonzero(sizes >= keep_fraction * sizes.max()))
    return compact(verts, faces[keep])


def keep_subject(verts, faces, up: np.ndarray, grow: float = 0.08, min_share: float | None = None):
    """Keep the largest part (by area) and the parts lying over its footprint seen from above;
    drops plate-rim and mat strips around the dish that are not connected to the food.
    ``min_share`` (v2) also keeps every part with at least that share of the largest part's
    area: a dish can be several separate pieces (two bread slices)."""
    from scipy.spatial import Delaunay

    labels = components(verts, faces)[faces[:, 0]]
    tri = verts[faces]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    sizes = np.bincount(labels, weights=area)
    main = int(np.argmax(sizes))
    R = frame(up)
    flat = (verts @ R.T)[:, [0, 2]]
    core = np.unique(faces[labels == main])
    centre = flat[core].mean(axis=0)
    hull = Delaunay(centre + (flat[core] - centre) * (1 + grow))
    inside = hull.find_simplex(flat) >= 0
    keep_label = np.zeros(len(sizes), bool)
    for label in np.flatnonzero(sizes > 0):
        ids = np.unique(faces[labels == label])
        keep_label[label] = label == main or inside[ids].mean() >= 0.6
        if min_share is not None and sizes[label] >= min_share * sizes[main]:
            keep_label[label] = True
    return compact(verts, faces[keep_label[labels]])


def compact(verts, faces):
    used = np.unique(faces)
    remap = np.full(len(verts), -1, np.int64)
    remap[used] = np.arange(len(used))
    return verts[used], remap[faces]


def taubin(verts, faces, iterations: int = 6, lam: float = 0.5, mu: float = -0.53):
    """Volume-preserving smoothing (removes voxel stair-steps and stereo noise)."""
    from scipy.sparse import coo_matrix, diags

    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])
    n = len(verts)
    A = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n)).tocsr()
    A.data[:] = 1
    degree = np.asarray(A.sum(axis=1)).ravel()
    L = diags(1 / np.maximum(degree, 1)) @ A
    v = verts.copy()
    for _ in range(iterations):
        v = v + lam * (L @ v - v)
        v = v + mu * (L @ v - v)
    return v


def simplify(verts, faces, target: int):
    if len(faces) <= target:
        return verts, faces
    import fast_simplification

    v, f = fast_simplification.simplify(
        verts.astype(np.float32), faces.astype(np.int32), 1 - target / len(faces)
    )
    return v.astype(np.float64), f.astype(np.int64)


# ---------------------------------------------------------------- 4. texture


def _raster_ids(tri2d: np.ndarray, order: np.ndarray, shape) -> np.ndarray:
    """Draw triangles in ``order`` (later wins) into an id image; -1 where nothing was drawn."""
    import cv2

    canvas = np.zeros(shape, np.int32)
    pts = np.round(tri2d * 16).astype(np.int32)
    for index in order:
        cv2.fillConvexPoly(canvas, pts[index], int(index) + 1, lineType=cv2.LINE_8, shift=4)
    return canvas - 1


def zbuffer(view: View, verts, faces) -> np.ndarray:
    """Front surface depth per pixel (painter's algorithm), as the 3x3 maximum so a point is
    visible when it is no farther than the front surface anywhere in its pixel neighbourhood."""
    import cv2

    h, w = view.image.shape[:2]
    uv, z = view.project(verts)
    depth = z[faces].mean(axis=1)
    deepest = z[faces].max(axis=1)  # a point anywhere on the front triangle passes
    front = (z[faces] > 0).all(axis=1)
    order = np.flatnonzero(front)[np.argsort(-depth[front])]
    ids = _raster_ids(uv[faces], order, (h, w))
    zb = np.where(ids >= 0, deepest[np.maximum(ids, 0)], 0).astype(np.float32)
    return cv2.dilate(zb, np.ones((3, 3), np.uint8))


def unwrap(verts, faces):
    import xatlas

    atlas = xatlas.Atlas()
    atlas.add_mesh(verts.astype(np.float32), faces.astype(np.uint32))
    chart = xatlas.ChartOptions()
    pack = xatlas.PackOptions()
    pack.padding = 2
    pack.bilinear = True
    pack.resolution = 0
    atlas.generate(chart, pack)
    vmapping, indices, uvs = atlas[0]
    return vmapping.astype(np.int64), indices.astype(np.int64), uvs.astype(np.float64)


def _sample(image: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Bilinear colour at many sub-pixel positions (cv2.remap needs maps under 32k rows)."""
    import cv2

    n = len(uv)
    width = 4096
    rows = -(-n // width)
    maps = np.zeros((2, rows * width), np.float32)
    maps[:, :n] = uv.T
    out = cv2.remap(
        image,
        maps[0].reshape(rows, width),
        maps[1].reshape(rows, width),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return out.reshape(-1, 3)[:n].astype(np.float32)


def texels(faces, uvs, verts, size: int, return_bary: bool = False):
    """Every texel covered by a triangle: (rows, cols, triangle, 3D position[, barycentric])."""
    tex = uvs[faces] * size
    tex[..., 1] = size - tex[..., 1]  # v up, image rows down
    ids = _raster_ids(tex - 0.5, np.arange(len(faces)), (size, size))
    rows, cols = np.nonzero(ids >= 0)
    tri = ids[rows, cols]
    p = np.stack([cols, rows], -1).astype(np.float64)
    a, b, c = tex[tri, 0] - 0.5, tex[tri, 1] - 0.5, tex[tri, 2] - 0.5
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    bary = np.clip(np.stack([1 - l1 - l2, l1, l2], -1), 0, 1)
    bary /= np.maximum(bary.sum(axis=1, keepdims=True), 1e-12)
    world = (verts[faces[tri]] * bary[..., None]).sum(axis=1)
    if return_bary:
        return rows, cols, tri, world, bary
    return rows, cols, tri, world


def render_view(view: View, verts, faces, uvs, texture) -> tuple[np.ndarray, np.ndarray]:
    """Render the textured mesh into ``view`` (nearest triangle per pixel, bilinear texture).
    Returns (RGB image, mask of pixels the mesh covers); used to score appearance."""
    import cv2

    h, w = view.image.shape[:2]
    uv, z = view.project(verts)
    depth = z[faces].mean(axis=1)
    front = (z[faces] > 0).all(axis=1)
    order = np.flatnonzero(front)[np.argsort(-depth[front])]
    ids = _raster_ids(uv[faces], order, (h, w))
    rows, cols = np.nonzero(ids >= 0)
    tri = ids[rows, cols]
    p = np.stack([cols, rows], -1).astype(np.float64)
    a, b, c = uv[faces[tri, 0]], uv[faces[tri, 1]], uv[faces[tri, 2]]
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    bary = np.clip(np.stack([1 - l1 - l2, l1, l2], -1), 0, 1)
    bary /= np.maximum(bary.sum(axis=1, keepdims=True), 1e-12)
    st = (uvs[faces[tri]] * bary[..., None]).sum(axis=1)
    size = texture.shape[0]
    pix = np.stack([st[:, 0] * size - 0.5, (1 - st[:, 1]) * size - 0.5], -1)
    image = np.zeros((h, w, 3), np.uint8)
    image[rows, cols] = np.clip(_sample(texture, pix), 0, 255).astype(np.uint8)
    mask = np.zeros((h, w), bool)
    mask[rows, cols] = True
    return image, cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def psnr(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    err = (a[mask].astype(np.float64) - b[mask].astype(np.float64)) ** 2
    return float(10 * np.log10(255**2 / max(err.mean(), 1e-12))) if mask.any() else float("nan")


def push_pull(image: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Fill unknown pixels with mask-weighted averages from coarser levels (keeps known ones)."""
    import cv2

    colour = image.astype(np.float32) * known[..., None]
    weight = known.astype(np.float32)
    levels = [(colour, weight)]
    while min(colour.shape[:2]) > 1 and weight.min() == 0:
        colour = cv2.resize(
            colour,
            (max(1, colour.shape[1] // 2), max(1, colour.shape[0] // 2)),
            interpolation=cv2.INTER_AREA,
        )
        weight = cv2.resize(
            weight, (colour.shape[1], colour.shape[0]), interpolation=cv2.INTER_AREA
        )
        if colour.ndim == 2:
            colour = colour[..., None]
        levels.append((colour, weight))
    result = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)[..., None]
    for colour, weight in reversed(levels[:-1]):
        up = cv2.resize(result, (colour.shape[1], colour.shape[0]), interpolation=cv2.INTER_LINEAR)
        if up.ndim == 2:
            up = up[..., None]
        own = colour / np.maximum(weight, 1e-6)[..., None]
        alpha = np.clip(weight, 0, 1)[..., None]
        result = own * alpha + up * (1 - alpha)
    out = np.clip(result, 0, 255).astype(np.uint8)
    out[known > 0] = image[known > 0]
    return out


def bake(views, verts, faces, uvs, size: int, keep_ratio: float = 0.5):
    """Colour every texel from the photos that see it best.

    Visibility: z-buffer of the mesh itself in each photo. Weight: (cos angle)^3 / depth^2, and
    only views within ``keep_ratio`` of the best weight for that texel are blended (sharper than
    averaging all). Per-photo colour gains are estimated once and applied (exposure match).
    """

    rows, cols, tri, world = texels(faces, uvs, verts, size)
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    normals = fn[tri]
    weights = np.zeros((len(views), len(tri)), np.float16)
    for i, view in enumerate(views):
        zb = zbuffer(view, verts, faces)
        h, w = zb.shape
        uv, z = view.project(world)
        ui, vi = np.round(uv[:, 0]).astype(int), np.round(uv[:, 1]).astype(int)
        inside = (ui >= 1) & (ui < w - 1) & (vi >= 1) & (vi < h - 1) & (z > 0)
        seen = np.zeros(len(tri), bool)
        front = zb[vi[inside], ui[inside]]
        seen[inside] = (front > 0) & (z[inside] <= front * 1.002)
        ray = view.centre - world
        dist = np.linalg.norm(ray, axis=1)
        cos = (normals * ray).sum(axis=1) / np.maximum(dist, 1e-12)
        cos = np.abs(cos)  # marching-cubes winding is not oriented towards the cameras
        wv = np.where(seen & (cos > 0.15), cos**3 / np.maximum(dist, 1e-12) ** 2, 0)
        weights[i] = wv / max(float(wv.max()), 1e-30)
    weights = weights.astype(np.float32)
    best = weights.max(axis=0)
    weights[weights < keep_ratio * best] = 0
    gains = np.ones((len(views), 3), np.float32)
    for rnd in range(2):
        acc = np.zeros((len(tri), 3), np.float32)
        wsum = np.zeros(len(tri), np.float32)
        samples = []
        for i, view in enumerate(views):
            use = weights[i] > 0
            uv, _ = view.project(world[use])
            s = _sample(view.image, uv) * gains[i]
            acc[use] += s * weights[i, use, None]
            wsum[use] += weights[i, use]
            samples.append((use, s))
        blend = acc / np.maximum(wsum, 1e-12)[:, None]
        if rnd == 1:
            break
        for i, (use, s) in enumerate(samples):
            if use.sum() > 500:
                ratio = np.median(blend[use] + 1, axis=0) / np.median(s + 1, axis=0)
                gains[i] *= np.clip(ratio, 0.7, 1.4)
    covered = wsum > 0
    texture = np.zeros((size, size, 3), np.uint8)
    texture[rows[covered], cols[covered]] = np.clip(blend[covered], 0, 255)
    known = np.zeros((size, size), np.uint8)
    known[rows[covered], cols[covered]] = 1
    # fill texels no photo saw and the whole gutter from their neighbours (push-pull), so
    # mip-mapping never blends chart edges with black
    filled = push_pull(texture, known)
    return filled, {
        "size": size,
        "texels_on_surface": int(len(tri)),
        "texels_coloured": int(covered.sum()),
        "coverage": round(float(covered.mean()), 4) if len(tri) else 0.0,
        "gain_range": [round(float(gains.min()), 3), round(float(gains.max()), 3)],
    }


def trim_background_fringe(faces, uvs, texture, rings: int = 4):
    """Remove up to ``rings`` rings of open-edge triangles whose photo colour is brighter and
    greyer than the subject (white plate bleeding onto the food's cut edge). Returns the kept
    face mask. Dish interiors are never touched: only faces on an open boundary are tested."""
    import cv2

    h, w = texture.shape[:2]
    px = np.clip((uvs[:, 0] * w).astype(int), 0, w - 1)
    py = np.clip(((1 - uvs[:, 1]) * h).astype(int), 0, h - 1)
    hsv = cv2.cvtColor(texture, cv2.COLOR_RGB2HSV)[py, px].astype(np.float32)
    sat, val = hsv[:, 1], hsv[:, 2]
    face_sat, face_val = sat[faces].mean(axis=1), val[faces].mean(axis=1)
    light = (face_val > np.percentile(face_val, 85) + 10) & (face_sat < np.median(face_sat) * 0.7)
    keep = np.ones(len(faces), bool)
    for _ in range(rings):
        boundary = _open_edge_faces(faces[keep])
        idx = np.flatnonzero(keep)[boundary]
        drop = idx[light[idx]]
        if not len(drop):
            break
        keep[drop] = False
    return keep


def _open_edge_faces(faces) -> np.ndarray:
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    _, inverse, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    open_edge = counts[inverse.ravel()] == 1
    return open_edge.reshape(3, -1).any(axis=0)


def close_to_floor(positions, faces, uvs, min_height: float):
    """Drop a wall from every open boundary edge straight down to the floor (Y=0).

    Food resting on a plate is seen from above; its sides are often not photographed. Without
    walls the surface is a paper-thin sheet hovering above the table in AR. Each wall vertex
    reuses the UV of the boundary vertex above it, so the wall takes the edge's photo colour.
    Returns new arrays and the number of wall triangles (reported; never counted as measured).
    """
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    key = np.sort(edges, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    boundary = edges[counts[inverse.ravel()] == 1]
    boundary = boundary[(positions[boundary, 1] > min_height).any(axis=1)]
    if not len(boundary):
        return positions, faces, uvs, 0
    tops = np.unique(boundary)
    below = {int(v): len(positions) + i for i, v in enumerate(tops)}
    ground = positions[tops].copy()
    ground[:, 1] = 0
    a, b = boundary[:, 0], boundary[:, 1]
    a2 = np.array([below[int(v)] for v in a])
    b2 = np.array([below[int(v)] for v in b])
    walls = np.concatenate([np.stack([b, a, a2], 1), np.stack([b, a2, b2], 1)])
    return (
        np.concatenate([positions, ground]),
        np.concatenate([faces, walls]),
        np.concatenate([uvs, uvs[tops]]),
        int(len(walls)),
    )


# ---------------------------------------------------------------- 5. metric scale


def marker_detector(dictionary: str = "DICT_4X4_50"):
    """ArUco detector shared with the measurement sheet (``capture.sheet``)."""
    import cv2

    parameters = cv2.aruco.DetectorParameters()
    # sub-pixel corners: on the 14 real bread cameras with a drawn 50 mm sheet this cut the
    # scale error from 0.33 % to 0.13 % and the side spread from 0.62 % to 0.36 %
    parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(
        cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, dictionary)), parameters
    )


def scale_from_marker(views: list[View], marker_mm: float, dictionary: str = "DICT_4X4_50"):
    """Metric scale from a printed ArUco marker of known side length seen in >= 2 views.

    Corners are triangulated (linear DLT) from every view that detects the marker; the scale is
    the known side divided by the mean triangulated side. The relative spread of the sides is
    reported as the scale uncertainty. Returns None when no marker is seen twice.
    """
    import cv2

    detector = marker_detector(dictionary)
    seen: dict[int, list] = {}
    for view in views:
        gray = cv2.cvtColor(view.image, cv2.COLOR_RGB2GRAY)
        corners, ids, _ = detector.detectMarkers(gray)
        if ids is None:
            continue
        for marker, quad in zip(ids.ravel(), corners, strict=True):
            seen.setdefault(int(marker), []).append((view, quad.reshape(4, 2)))
    return scale_from_observations(seen, marker_mm, f"aruco {dictionary}")


def scale_from_observations(seen: dict, marker_mm: float, method: str):
    results = []
    for marker, observations in sorted(seen.items()):
        if len(observations) < 2:
            continue
        corners3d = np.array(
            [triangulate([(v, quad[c]) for v, quad in observations]) for c in range(4)]
        )
        sides = np.linalg.norm(corners3d - np.roll(corners3d, -1, axis=0), axis=1)
        results.append(
            {
                "marker": marker,
                "views": len(observations),
                "sides_units": [round(float(s), 6) for s in sides],
            }
        )
    if not results:
        return None
    sides = np.concatenate([r["sides_units"] for r in results])
    return {
        "method": method,
        "marker_mm": marker_mm,
        "metres_per_unit": float(marker_mm / 1000 / sides.mean()),
        "relative_spread": round(float(sides.std() / sides.mean()), 5),
        "markers": results,
    }


def triangulate(observations) -> np.ndarray:
    rows = []
    for view, (u, v) in observations:
        P = view.K @ np.hstack([view.R, view.t[:, None]])
        rows += [u * P[2] - P[0], v * P[2] - P[1]]
    _, _, vt = np.linalg.svd(np.array(rows))
    X = vt[-1]
    return X[:3] / X[3]


# ---------------------------------------------------------------- pipeline


def depth_maps(views, cloud, neighbours, options: Options):
    """Plane-sweep every view, then keep only cross-view consistent depths."""
    depths = []
    for r, view in enumerate(views):
        visible = cloud["xyz"][np.isin(cloud["ids"], list(view.point_ids))]
        _, z = view.project(visible)
        z = z[z > 0]
        if len(z) < 20 or not neighbours[r]:
            depths.append(np.zeros(view.image.shape[:2], np.float32))
            continue
        near, far = np.percentile(z, 1) * 0.85, np.percentile(z, 99) * 1.15
        depth, _ = depth_map(views, r, neighbours[r], near, far, options)
        depths.append(depth)
    raw_valid = [float((d > 0).mean()) for d in depths]
    return consistent(views, depths, neighbours, options), raw_valid


def _depth_previews(views, depths, folder: Path) -> None:
    import cv2

    folder.mkdir(parents=True, exist_ok=True)
    for view, depth in zip(views, depths, strict=True):
        valid = depth > 0
        vis = np.zeros(depth.shape, np.uint8)
        if valid.any():
            lo, hi = np.percentile(depth[valid], [2, 98])
            vis[valid] = np.clip(255 - (depth[valid] - lo) / max(hi - lo, 1e-9) * 230, 25, 255)
        colour = cv2.applyColorMap(vis, cv2.COLORMAP_TURBO) * valid[..., None]
        cv2.imwrite(str(folder / (Path(view.name).stem.replace("/", "_") + ".png")), colour)


def image_files(images: Path) -> list[Path]:
    return sorted(
        p
        for p in images.rglob("*")
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )


def run(
    images: Path,
    out: Path,
    options: Options | None = None,
    marker_mm: float | None = None,
    resume: bool = False,
):
    """Full pipeline. Returns (summary, mesh dict or None); the caller writes packages."""
    import cv2

    options = options or Options()
    cv2.setNumThreads(options.threads)
    cv2.setRNGSeed(options.seed)
    timings = {}
    clock = monotonic()
    files = image_files(images)
    summary = {
        "format": "menuar.surface.v1",
        "version": options.version,
        "options": options.as_dict(),
        "inputs": [
            {"name": p.relative_to(images).as_posix(), "sha256": sha256(p.read_bytes()).hexdigest()}
            for p in files
        ],
        "status": "failed",
    }
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    cached = work / "poses.json"
    if resume and cached.exists():
        poses = json.loads(cached.read_text("utf-8"))
    else:
        poses = sparse(images, work, options)
        cached.write_text(json.dumps(poses), "utf-8")
    timings["sparse_s"] = round(monotonic() - clock, 2)
    summary["sparse"] = poses
    if poses["best"] is None:
        summary["reason"] = "no_registered_model"
        return summary, None
    best = next(m for m in poses["models"] if m["id"] == poses["best"])
    summary.update(
        registered=best["registered"],
        sparse_points=best["points"],
        mean_reprojection_px=best["mean_reprojection_px"],
    )
    if best["registered"] < 3:
        summary["reason"] = "too_few_registered_views"
        return summary, None

    clock = monotonic()
    views, cloud = undistorted_views(images, work, poses["best"], options.mvs_width)
    neighbours = choose_neighbours(views, options.neighbours)
    depth_cache = work / "depths.npz"
    if resume and depth_cache.exists():
        stored = np.load(depth_cache)
        depths = [stored[f"d{i}"] for i in range(len(views))]
        raw_valid = list(stored["raw_valid"])
    else:
        depths, raw_valid = depth_maps(views, cloud, neighbours, options)
        maps = {f"d{i}": d for i, d in enumerate(depths)}  # cameras may differ in size
        np.savez_compressed(depth_cache, raw_valid=np.array(raw_valid), **maps)
    timings["depth_s"] = round(monotonic() - clock, 2)
    summary["depth"] = [
        {
            "name": v.name,
            "neighbours": [views[s].name for s in neighbours[i]],
            "valid_raw": round(float(raw_valid[i]), 4),
            "valid_consistent": round(float((depths[i] > 0).mean()), 4),
        }
        for i, v in enumerate(views)
    ]
    _depth_previews(views, depths, out / "depth")

    clock = monotonic()
    points = np.concatenate(
        [backproject(v, d)[d.reshape(-1) > 0] for v, d in zip(views, depths, strict=True)]
    )
    summary["dense_points"] = int(len(points))
    if len(points) < 1000:
        summary["reason"] = "too_few_dense_points"
        return summary, None
    target = look_at(views)
    orientation = up_direction(views, points, target, options.seed)
    up = orientation["up"]
    subject = points[common_region(views, points)]
    summary["placement"] = {
        "up_method": orientation["method"],
        "camera_arc_deg": orientation["camera_arc_deg"],
        "subject_points": int(len(subject)),
    }
    if len(subject) < 1000:
        summary["reason"] = "subject_not_in_most_views"
        return summary, None
    low, high = np.percentile(subject, 0.5, axis=0), np.percentile(subject, 99.5, axis=0)
    pad = (high - low) * 0.04
    sdf, weight, origin, size = tsdf(views, depths, low - pad, high + pad, options)
    verts, faces = surface_mesh(sdf, weight, origin, size)
    keep = common_region(views, verts)
    faces = faces[keep[faces].all(axis=1)]
    verts, faces = keep_subject(
        *compact(verts, faces), up, min_share=0.25 if options.realism else None
    )
    summary["mesh_raw_faces"] = int(len(faces))
    if options.realism:
        from ai.surface_realism import fill_holes

        verts, faces, summary["holes"] = fill_holes(verts, faces)
    verts = taubin(verts, faces)
    verts, faces = simplify(verts, faces, options.target_faces)
    verts, faces = keep_main(verts, faces, keep_fraction=0.01)
    timings["surface_s"] = round(monotonic() - clock, 2)

    clock = monotonic()
    tex_views, _ = undistorted_views(images, work, poses["best"], options.texture_width)
    vmap, tfaces, uvs = unwrap(verts, faces)
    if options.realism:
        from ai.surface_realism import fit_to_band

        uvs = fit_to_band(uvs)
    tverts = verts[vmap]
    texture, coverage = bake(tex_views, tverts, tfaces, uvs, options.texture_size)
    timings["texture_s"] = round(monotonic() - clock, 2)

    kept = trim_background_fringe(tfaces, uvs, texture)
    coverage["fringe_faces_removed"] = int((~kept).sum())
    used = np.unique(tfaces[kept])
    remap = np.full(len(tverts), -1, np.int64)
    remap[used] = np.arange(len(used))
    tverts, uvs, tfaces = tverts[used], uvs[used], remap[tfaces[kept]]
    R = frame(up)
    placed = (tverts - target) @ R.T
    floor = float(np.percentile(placed[:, 1], 0.5))
    placed[:, 1] -= floor
    walls = 0
    orm_map = None
    if options.realism:
        clock = monotonic()
        placed, tfaces, uvs, texture, orm_map, walls, coverage["realism"] = _realism(
            tex_views, tverts, placed, tfaces, uvs, texture, options
        )
        timings["realism_s"] = round(monotonic() - clock, 2)
    elif options.close_sides:
        height = float(placed[:, 1].max())
        placed, tfaces, uvs, walls = close_to_floor(placed, tfaces, uvs, height * 0.02)
    coverage["unobserved_side_wall_faces"] = walls
    marker = scale_from_marker(tex_views, marker_mm) if marker_mm else None
    if marker_mm and marker is None:
        summary["scale_note"] = "marker size given but no marker was seen in two views"
    extent = placed.max(axis=0) - placed.min(axis=0)
    summary.update(
        status="succeeded",
        faces=int(len(tfaces)),
        vertices=int(len(placed)),
        texture=coverage,
        extent_units=[round(float(e), 5) for e in extent],
        scale=marker,
        timings=timings,
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    return summary, {
        "positions": placed,
        "faces": tfaces,
        "uvs": uvs,
        "texture": texture,
        "orm": orm_map,
        "views": tex_views,
        "placement": {"R": R, "target": target, "floor": floor},
    }


def _realism(views, world, placed, faces, uvs, texture, options: Options):
    """v2 realism layer on the trimmed, placed surface (see ``ai.surface_realism``)."""
    from ai import surface_realism as real

    before = real.surface_report(placed, faces)
    spread, known = real.view_spread(views, world, faces, uvs)
    rough, rough_info = real.roughness_from_spread(spread, known)
    height = float(placed[:, 1].max())
    placed, faces, uvs, source_uv, wall_faces = real.walls_with_band(
        placed, faces, uvs, height * 0.02, options.texture_size
    )
    ao, where = real.ambient_occlusion(placed, faces, uvs)
    texture = texture.copy()
    painted = real.paint_walls(texture, faces, uvs, source_uv, placed, wall_faces, ao)
    size = ao.shape[0]
    strip = np.zeros(ao.shape, bool)
    strip[int(np.floor((1 - real.WALL_BAND) * size)) - 1 :] = True
    on_wall = wall_faces[where["tri"]]
    texel_ao = ao[where["rows"], where["cols"]]
    report = {
        "before_walls": before,
        "after_walls": real.surface_report(placed, faces),
        "wall_texels_painted": painted,
        "occlusion_mean_surface": round(float(texel_ao[~on_wall].mean()), 4),
        "occlusion_mean_walls": round(float(texel_ao[on_wall].mean()), 4)
        if on_wall.any()
        else None,
        "roughness": rough_info
        | {"mean_surface": round(float(rough[known].mean()), 4) if known.any() else None},
        "orm_size": size,
    }
    return placed, faces, uvs, texture, real.orm(ao, rough, strip), int(wall_faces.sum()), report


def to_world(mesh: dict) -> np.ndarray:
    """Positions of a ``run`` result back in reconstruction (camera) coordinates."""
    place = mesh["placement"]
    return (mesh["positions"] + [0, place["floor"], 0]) @ place["R"] + place["target"]


def held_out_appearance(mesh: dict, held_out: list[int], size: int) -> list[dict]:
    """Re-bake the texture without photo k, render the model from photo k's camera and score it
    against that photo (PSNR over the pixels the model covers). Measures how real the model
    looks from a viewpoint whose photo it never used."""
    views = mesh["views"]
    world = to_world(mesh)
    results = []
    for k in held_out:
        others = [v for i, v in enumerate(views) if i != k]
        texture, _ = bake(others, world, mesh["faces"], mesh["uvs"], size)
        image, mask = render_view(views[k], world, mesh["faces"], mesh["uvs"], texture)
        results.append(
            {
                "photo": views[k].name,
                "psnr_db": round(psnr(image, views[k].image, mask), 2),
                "covered_px": int(mask.sum()),
            }
        )
    return results
