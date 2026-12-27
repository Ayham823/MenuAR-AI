"""Recorded scenes for :mod:`ai.view_benchmark`: scanned objects with depth, and real food photos.

``ScannedObject``: one HILO object. Camera positions and depth are given, and the scan is an
independent reference in millimetres. ``FoodVideo``: photos of a real dish. Links, camera
positions and shape all come from the taken photos; the reference is the model of the whole video,
which is not independent, and lengths are relative to the food's width.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

from ai import surface as sf
from ai.view_benchmark import Evidence, unit

DEPTH_VOXEL = 0.003
DEPTH_TRUNC = 0.012
FLOOR = 0.006  # depth noise hides the lowest millimetres in the table
MARGIN = 0.012


def ring(azimuth: float, elevation: float, count: int, step: float) -> np.ndarray:
    a = np.radians(azimuth + step * np.arange(1, count + 1))
    e = np.radians(elevation)
    return np.c_[np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.full(count, np.sin(e))]


def move(points, matrix):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


# ---------------------------------------------------------------- scanned objects (HILO)


def read_obj(path: Path):
    verts, faces = [], []
    for line in path.read_text("utf-8").splitlines():
        if line.startswith("v "):
            verts.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            faces.append([int(x.split("/")[0]) - 1 for x in line.split()[1:4]])
    return np.array(verts), np.array(faces)


def load_hilo(root: Path, scene: str):
    """``(views, depths, scans, files)`` in metres on the table (z up)."""
    import cv2

    folder = root / "HILO_Scenes" / scene
    read = lambda p: json.loads(p.read_text("utf-8"))  # noqa: E731
    table = np.array(read(folder / "arc0_image7_wrt_table.json"))
    lens = {
        arc: np.array(read(root / "HILO_Scenes" / f"cam_params_arc{group}.json")["depth_K"], float)
        for group in ("0123", "4567")
        for arc in group
    }
    poses = read(folder / "camera_poses.json")
    order = sorted(poses, key=lambda n: (n.split("_")[0], int(n.split("image")[1])))
    views, depths, files = [], [], []
    for name in order:
        file = folder / "depth_undistorted" / f"{name}.png"
        depth = cv2.imread(str(file), cv2.IMREAD_UNCHANGED).astype(np.float32) / 1000
        matrix = table @ np.array(poses[name])
        R = matrix[:3, :3].T
        blank = np.zeros((*depth.shape, 3), np.uint8)
        views.append(sf.View(name, blank, lens[name[3]], R, -R @ matrix[:3, 3] / 1000))
        depths.append(sf.drop_edges(depth))
        files.append(file)
    scans = {}
    for item in read(folder / "object_pose_wrt_arc0_image7.json"):
        verts, faces = read_obj(
            root / "HILO_Objects/simplified" / f"{item['Model']}_simplified.obj"
        )
        scans[item["Model"]] = move(verts, table @ np.array(item["trans"])) / 1000, faces
    return views, depths, scans, files


def settle(source, target_verts, target_faces, limit: float = 0.02, rounds: int = 30):
    """Small rigid move of ``source`` points onto a mesh (trimmed point-to-plane ICP)."""
    from scipy.spatial import cKDTree
    from scipy.spatial.transform import Rotation

    corners = target_verts[target_faces]
    normal = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    middle = corners.mean(axis=1)
    tree = cKDTree(middle)
    total = np.eye(4)
    centre = source.mean(axis=0)
    for _ in range(rounds):
        now = move(source, total)
        far, at = tree.query(now, distance_upper_bound=limit)
        ok = np.isfinite(far)
        p, n = now[ok], normal[at[ok]]
        gap = ((middle[at[ok]] - p) * n).sum(axis=1)
        keep = np.abs(gap) <= np.percentile(np.abs(gap), 80)
        rows = np.c_[np.cross(p - centre, n), n][keep]
        # The small ridge keeps flat objects from sliding along the table.
        ridge = len(rows) * 1e-3 * np.diag([1e-3, 1e-3, 1e-3, 1, 1, 1])
        x = np.linalg.solve(rows.T @ rows + ridge, rows.T @ gap[keep])
        step = np.eye(4)
        step[:3, :3] = Rotation.from_rotvec(x[:3]).as_matrix()
        step[:3, 3] = centre + x[3:] - step[:3, :3] @ centre
        total = step @ total
    return total


class ScannedObject:
    sensor = "depth"
    step_deg = None  # positions are known, so no photo can fail to link

    def __init__(self, name, views, depths, scan, files, settle_scan: bool = True):
        from scipy.spatial import Delaunay

        self.name, self.views, self.depths, self.files = name, views, depths, files
        self.names = [v.name for v in views]
        self.reference = scan
        self.up = (0, 0, 1)
        self.shift = None
        self._frame(Delaunay)
        if settle_scan:
            everything = self.build(tuple(range(len(views))))
            from ai.geometry_score import sample

            points = sample(*scan, 5000)[0]
            matrix = settle(points[points[:, 2] > FLOOR], *everything)
            moved = move(scan[0], matrix)
            self.shift = round(float(np.linalg.norm(moved - scan[0], axis=1).mean()) * 1000, 2)
            self.reference = moved, scan[1]
            self._frame(Delaunay)
        self._points = {}

    def _frame(self, hull):
        verts = self.reference[0]
        low, high = verts.min(axis=0), verts.max(axis=0)
        self.low, self.high = low - 0.025, high + 0.025
        self.low[2] = -0.01
        self.middle = (low + high) / 2
        self.sites = np.array([v.centre for v in self.views]) - self.middle
        self.footprint = hull(verts[:, :2])

    def inside(self, points) -> np.ndarray:
        """On the object's own place on the table (12 mm margin), above the table's noise."""
        inward = self.middle[:2] - points[:, :2]
        far = np.maximum(np.linalg.norm(inward, axis=1, keepdims=True), 1e-9)
        moved = points[:, :2] + inward / far * np.minimum(MARGIN, far)
        return (self.footprint.find_simplex(moved) >= 0) & (points[:, 2] > FLOOR)

    def plan(self, start, count):
        """One ring at 45 degrees; from nine photos on, two thirds at 30 and the rest at 65."""
        x, y, _ = self.sites[list(start)].mean(axis=0)
        azimuth = np.degrees(np.arctan2(y, x))
        if count <= 8:
            return ring(azimuth, 45, count, 360 / (count + 1))
        high = count // 3
        low = count - high
        return np.r_[
            ring(azimuth, 30, low, 360 / (low + 1)),
            ring(azimuth + 180 / high, 65, high, 360 / high),
        ]

    def _voxels(self, i):
        if i not in self._points:
            depth = self.depths[i]
            world = sf.backproject(self.views[i], depth)[depth.reshape(-1) > 0]
            near = ((world > self.low) & (world < self.high)).all(axis=1)
            world = world[near]
            world = world[self.inside(world)]
            self._points[i] = np.unique(np.floor(world / 0.006).astype(int), axis=0)
        return self._points[i]

    def evidence(self, taken) -> Evidence:
        cells = [self._voxels(i) for i in taken]
        every, which = np.unique(np.concatenate(cells), axis=0, return_inverse=True)
        photo = np.repeat(np.arange(len(taken)), [len(c) for c in cells])
        seen = np.zeros((len(every), len(taken)), bool)
        seen[which.ravel(), photo] = True
        return Evidence((every + 0.5) * 0.006 - self.middle, seen, np.ones(len(taken), bool))

    def build(self, taken):
        size = (self.high - self.low).max()
        options = sf.Options(
            voxels=round(size / DEPTH_VOXEL), trunc_voxels=DEPTH_TRUNC / DEPTH_VOXEL
        )
        grid = sf.tsdf(
            [self.views[i] for i in taken], [self.depths[i] for i in taken],
            self.low, self.high, options,
        )  # fmt: skip
        try:
            verts, faces = sf.surface_mesh(*grid, min_weight=max(1, len(taken) // 30))
        except (ValueError, RuntimeError):
            return None  # no surface in the box
        faces = faces[self.inside(verts)[faces].all(axis=1)]
        if not len(faces):
            return None
        verts, faces = sf.keep_main(*sf.compact(verts, faces))
        return sf.taubin(verts, faces), faces


# ---------------------------------------------------------------- real food photos


FOOD = dict(mvs_width=320, planes=64, voxels=128)


def _directions(model, names):
    """Unit vector from the point every camera looks at to each camera."""
    images = {i.name: i for i in model.images.values()}
    poses = [np.asarray(images[n].cam_from_world().matrix()) for n in names]
    views = [sf.View(n, None, None, p[:, :3], p[:, 3]) for n, p in zip(names, poses, strict=True)]
    return unit(np.array([v.centre for v in views]) - sf.look_at(views))


def prepare_video(photos: Path, masks: Path, sparse: Path, out: Path, threads=3, reach_deg=35):
    """Undistort with the whole video's lens, then find features and match nearby photos once."""
    import cv2
    import pycolmap as pc

    pc.logging.minloglevel = 2
    pc.set_random_seed(42)
    out.mkdir(parents=True)
    pc.undistort_images(out / "food", sparse, photos)
    copies = out / "mask-copies"
    copies.mkdir()
    for file in sorted(photos.iterdir()):
        cv2.imwrite(str(copies / file.name), cv2.imread(str(next(masks.glob(f"{file.stem}.*")))))
    pc.undistort_images(out / "mask", sparse, copies)
    model = pc.Reconstruction(out / "food/sparse")
    lens = next(iter(model.cameras.values()))
    reader = pc.ImageReaderOptions(
        camera_model="PINHOLE", camera_params=",".join(map(str, lens.params))
    )
    extraction = pc.FeatureExtractionOptions(max_image_size=1000, num_threads=threads)
    extraction.use_gpu = False
    extraction.sift.max_num_features = 2048
    extraction.sift.max_num_orientations = 1
    database = out / "database.db"
    pc.extract_features(
        database, out / "food/images", camera_mode=pc.CameraMode.SINGLE,
        reader_options=reader, extraction_options=extraction, device=pc.Device.cpu,
    )  # fmt: skip
    names = sorted(p.name for p in (out / "food/images").iterdir())
    # Every pair of photos taken from similar directions, also when the video passes twice.
    way = _directions(model, names)
    near = np.triu(way @ way.T > np.cos(np.radians(reach_deg)), 1)
    pairs = [f"{names[i]} {names[j]}\n" for i, j in np.argwhere(near)]
    (out / "pairs.txt").write_text("".join(pairs), "utf-8")
    pc.match_image_pairs(
        database,
        matching_options=pc.FeatureMatchingOptions(num_threads=threads, use_gpu=False),
        pairing_options=pc.ImportedPairingOptions(match_list_path=str(out / "pairs.txt")),
        device=pc.Device.cpu,
    )


class FoodVideo:
    sensor = "photo"
    up = (0, 0, 1)

    def __init__(self, name: str, folder: Path, work: Path, step_deg: float = 10.0):
        import cv2
        import pycolmap as pc

        cv2.setNumThreads(1)
        pc.logging.minloglevel = 2
        self.name, self.folder, self.work, self.step_deg = name, folder, work, step_deg
        self.options = sf.Options(**FOOD)
        whole = pc.Reconstruction(folder / "food/sparse")
        self.names = sorted(i.name for i in whole.images.values())
        self.files = [folder / "food/images" / n for n in self.names]
        self._models = {}
        self._windows()
        views, cloud = self._views(whole, range(len(self.names)))
        # Put the food at the origin, z up, 0.1 m wide ("mm" in the scores are then % of width).
        target = sf.look_at(views)
        up = sf.up_direction(views, cloud["xyz"], target, 0)["up"]
        R = sf.frame(up)[[0, 2, 1]] * np.array([[1], [-1], [1]])
        self.frame = np.eye(4)
        self.frame[:3, :3], self.frame[:3, 3] = R, -R @ target
        cached = folder / "reference.npz"
        if cached.exists():
            stored = np.load(cached)
            self.frame, self.reference = stored["frame"], (stored["verts"], stored["faces"])
        else:
            depths = self._depths(views, cloud)
            points = np.concatenate(
                [sf.backproject(v, d)[d.ravel() > 0] for v, d in zip(views, depths, strict=True)]
            )
            points = move(points, self.frame)
            low, high = np.percentile(points, [1, 99], axis=0)
            scale = 0.1 / (high - low)[:2].max()
            self.frame = np.diag([scale, scale, scale, 1]) @ self.frame
            pad = 0.006
            self.box = low * scale - pad, high * scale + pad
            self.reference = self._mesh(views, depths, self.frame, min_weight=4)
            np.savez_compressed(
                cached, frame=self.frame, verts=self.reference[0], faces=self.reference[1]
            )
        verts = self.reference[0]
        self.box = verts.min(axis=0) - 0.008, verts.max(axis=0) + 0.008
        self.sites = move(np.array([v.centre for v in views]), self.frame) - verts.mean(axis=0)

    def _windows(self):
        """Food masks, and one window size that holds the food in every photo (stereo runs only
        there)."""
        import cv2

        self.masks, self.small, boxes = {}, {}, []
        for name in self.names:
            mask = cv2.imread(str(self.folder / "mask/images" / name), 0) > 127
            size = (
                self.options.mvs_width,
                round(mask.shape[0] * self.options.mvs_width / mask.shape[1]),
            )
            self.masks[name] = mask
            small = cv2.resize(mask.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
            self.small[name] = small > 0
            rows, columns = np.nonzero(small)
            boxes.append([columns.min(), rows.min(), columns.max() + 1, rows.max() + 1])
        boxes, margin = np.array(boxes), 12
        full = np.array(size)
        self.window = np.minimum((boxes[:, 2:] - boxes[:, :2]).max(axis=0) + 2 * margin, full)
        corner = (boxes[:, 2:] + boxes[:, :2] - self.window) // 2
        self.corners = dict(
            zip(self.names, np.clip(corner, 0, full - self.window).tolist(), strict=True)
        )

    def _views(self, model, ids):
        """Pinhole views at stereo width, cut to the window around the food."""
        import cv2

        by_name = {i.name: i for i in model.images.values()}
        views = []
        for i in ids:
            image = by_name.get(self.names[i])
            if image is None or not image.has_pose:
                continue
            bgr = cv2.imread(str(self.files[i]))
            s = self.options.mvs_width / bgr.shape[1]
            size = (self.options.mvs_width, round(bgr.shape[0] * s))
            fx, fy, cx, cy = model.cameras[image.camera_id].params[:4]
            K = np.array(
                [[fx * s, 0, (cx + 0.5) * s - 0.5], [0, fy * s, (cy + 0.5) * s - 0.5], [0, 0, 1]]
            )
            pose = np.asarray(image.cam_from_world().matrix())
            ids3 = {p.point3D_id for p in image.points2D if p.has_point3D()}
            rgb = cv2.cvtColor(cv2.resize(bgr, size, interpolation=cv2.INTER_AREA), 4)
            x, y = self.corners[self.names[i]]
            w, h = self.window
            K[:2, 2] -= x, y
            rgb = rgb[y : y + h, x : x + w].copy()
            views.append(sf.View(self.names[i], rgb, K, pose[:, :3], pose[:, 3], ids3))
        points = model.points3D
        cloud = {
            "xyz": np.array([p.xyz for p in points.values()]).reshape(-1, 3),
            "ids": np.array(list(points.keys())),
        }
        return views, cloud

    def _depths(self, views, cloud):
        near = sf.choose_neighbours(views, self.options.neighbours)
        inside = np.zeros(len(cloud["xyz"]))
        for view in views:
            inside += self._on_food_at(view, cloud["xyz"])
        food = cloud["xyz"][inside > 0.8 * len(views)]
        depths = []
        for r, view in enumerate(views):
            z = view.project(food)[1]
            if len(food) < 20 or not near[r]:
                depths.append(np.zeros(view.image.shape[:2], np.float32))
                continue
            closest, farthest = np.percentile(z, 2) * 0.9, np.percentile(z, 98) * 1.1
            depths.append(sf.depth_map(views, r, near[r], closest, farthest, self.options)[0])
        depths = sf.consistent(views, depths, near, self.options)
        for view, depth in zip(views, depths, strict=True):
            (x, y), (h, w) = self.corners[view.name], depth.shape
            depth[~self.small[view.name][y : y + h, x : x + w]] = 0
        return depths

    def _mesh(self, views, depths, matrix, min_weight=2):
        scale = np.cbrt(np.linalg.det(matrix[:3, :3]))
        R = matrix[:3, :3] / scale
        moved = [
            sf.View(v.name, v.image, v.K, v.R @ R.T, scale * v.t - v.R @ R.T @ matrix[:3, 3])
            for v in views
        ]
        grid = sf.tsdf(moved, [d * np.float32(scale) for d in depths], *self.box, self.options)
        try:
            verts, faces = sf.surface_mesh(*grid, min_weight=min_weight)
        except (ValueError, RuntimeError):
            return None
        if not len(faces):
            return None
        verts, faces = sf.keep_main(*sf.compact(verts, faces))
        return sf.taubin(verts, faces), faces

    def start(self, first: int, count: int, apart_deg: float = 4.0) -> tuple[int, ...]:
        """``count`` neighbouring photos, each at least ``apart_deg`` from the others."""
        way = unit(self.sites)
        chosen = [first]
        for i in np.argsort(-np.round(way @ way[first], 9), kind="stable"):
            if len(chosen) < count and (way[chosen] @ way[i]).max() < np.cos(np.radians(apart_deg)):
                chosen.append(int(i))
        return tuple(chosen)

    def plan(self, start, count):
        """Walk on in one direction, in equal steps no longer than a photo can still link."""
        x, y, z = self.sites[list(start)].T
        turn = np.degrees(np.unwrap(np.arctan2(y, x)))
        way = 1 if turn[-1] >= turn[0] else -1
        height = np.degrees(np.arctan2(z, np.hypot(x, y))).mean()
        step = min(self.step_deg, (360 - np.ptp(turn)) / (count + 1))
        return ring(turn[-1], height, count, way * step)

    def _model(self, taken):
        """Cameras and points from the taken photos alone, and their place in the common frame."""
        import pycolmap as pc

        from ai.depth_reference import similarity

        key = tuple(sorted(taken))
        if key in self._models:
            return self._models[key]
        shutil.rmtree(self.work, ignore_errors=True)
        self.work.mkdir(parents=True)
        options = pc.IncrementalPipelineOptions(
            num_threads=1, ba_use_gpu=False, random_seed=42, min_model_size=3,
            ba_refine_focal_length=False, ba_refine_principal_point=False,
            ba_refine_extra_params=False,
        )  # fmt: skip
        options.image_names = [self.names[i] for i in key]
        maps = pc.incremental_mapping(
            self.folder / "database.db", self.folder / "food/images", self.work, options=options
        )
        model = max(
            maps.values(), key=lambda m: (m.num_reg_images(), m.num_points3D()), default=None
        )
        matrix = None
        if model is not None:
            at = {i.name: i.projection_center() for i in model.images.values() if i.has_pose}
            ids = [i for i in key if self.names[i] in at]
            s, R, t = similarity(np.array([at[self.names[i]] for i in ids]), self._own(ids))
            matrix = np.eye(4)
            matrix[:3, :3], matrix[:3, 3] = s * R, t
        self._models = {key: (model, matrix)}  # only the newest is needed again
        return model, matrix

    def _own(self, ids):
        return self.sites[ids] + self.reference[0].mean(axis=0)

    def evidence(self, taken) -> Evidence:
        model, matrix = self._model(taken)
        if model is None:
            nothing = np.zeros((0, len(taken)), bool)
            return Evidence(np.zeros((0, 3)), nothing, np.zeros(len(taken), bool))
        column = {self.names[i]: k for k, i in enumerate(taken)}
        images = {k: i for k, i in model.images.items() if i.has_pose}
        linked = np.zeros(len(taken), bool)
        linked[[column[i.name] for i in images.values()]] = True
        points, seen = [], []
        for key in sorted(model.points3D):
            point = model.points3D[key]
            row = np.zeros(len(taken), bool)
            on_food = []
            for part in point.track.elements:
                image = images[part.image_id]
                row[column[image.name]] = True
                on_food.append(self._on_food(image.name, image.points2D[part.point2D_idx].xy))
            if np.mean(on_food) > 0.5:
                points.append(point.xyz)
                seen.append(row)
        points = np.array(points).reshape(-1, 3)
        seen = np.array(seen, bool).reshape(-1, len(taken))
        return Evidence(move(points, matrix) - self.reference[0].mean(axis=0), seen, linked)

    def _on_food_at(self, view, points):
        uv, z = view.project(points)
        at = np.rint(uv + self.corners[view.name]).astype(int)
        mask = self.small[view.name]
        ok = (z > 0) & (at >= 0).all(axis=1) & (at < mask.shape[::-1]).all(axis=1)
        ok[ok] = mask[at[ok, 1], at[ok, 0]]
        return ok

    def _on_food(self, name, xy) -> bool:
        mask = self.masks[name]
        x, y = int(xy[0]), int(xy[1])
        return 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] and bool(mask[y, x])

    def build(self, taken):
        model, matrix = self._model(taken)
        if model is None:
            return None
        views, cloud = self._views(model, sorted(taken))
        return self._mesh(views, self._depths(views, cloud), matrix)
