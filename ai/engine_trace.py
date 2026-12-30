"""Run a pinned engine unchanged and record where its cameras stand around the finished model.

    python -m ai.engine_trace <engine module> [engine arguments]

The engines write a GLB in its own display frame and drop the link to the cameras. Without that
link nobody can check the model against the photos. This wrapper calls the engine's own module and
keeps what passes through ``ai.surface.bake`` (cameras and mesh in camera space) and
``ai.textured_ar.place`` (the display frame). It changes no value and writes ``trace.npz`` beside
``summary.json``. When anything is missing it writes nothing: the check then says so.

It also names the step that is really running (align, shape, texture or package) in ``stage.txt``
in the working folder. There is no percentage, because no engine measures one.
"""

from __future__ import annotations

import importlib
import os
import runpy
import sys
from pathlib import Path

import numpy as np

EDGE = 640  # longest side of the stored photos
VIEWS = 40


def similarity(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, float]:
    """4x4 similarity that takes ``source`` to ``target`` (Umeyama) and its largest error."""
    a, b = source.astype(np.float64), target.astype(np.float64)
    ma, mb = a.mean(axis=0), b.mean(axis=0)
    u, s, vt = np.linalg.svd((b - mb).T @ (a - ma) / len(a))
    flip = np.diag([1, 1, np.sign(np.linalg.det(u) * np.linalg.det(vt))])
    turn = u @ flip @ vt
    scale = float((s * np.diag(flip)).sum() / ((a - ma) ** 2).sum(axis=1).mean())
    out = np.eye(4)
    out[:3, :3] = scale * turn
    out[:3, 3] = mb - scale * turn @ ma
    return out, float(np.abs(a @ out[:3, :3].T + out[:3, 3] - b).max())


def small(image: np.ndarray, K: np.ndarray, edge: int = EDGE) -> tuple[np.ndarray, np.ndarray]:
    """Photo and camera matrix at no more than ``edge`` pixels."""
    import cv2

    h, w = image.shape[:2]
    scale = min(1.0, edge / max(h, w))
    size = (round(w * scale), round(h * scale))
    sx, sy = size[0] / w, size[1] / h
    K = np.array(
        [
            [K[0, 0] * sx, 0, (K[0, 2] + 0.5) * sx - 0.5],
            [0, K[1, 1] * sy, (K[1, 2] + 0.5) * sy - 0.5],
            [0, 0, 1],
        ]
    )
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA), K


def stage(name: str) -> None:
    """Replace ``stage.txt``. Losing a step name must never stop an engine."""
    try:
        draft = Path("stage.tmp")
        draft.write_text(name, "ascii")
        os.replace(draft, "stage.txt")
    except OSError:
        pass


def write(path: Path, views, images: dict, display_to_world: np.ndarray, error: float) -> None:
    keep = np.unique(np.linspace(0, len(views) - 1, min(VIEWS, len(views))).astype(int))
    parts = {}
    for i, k in enumerate(keep):
        view = views[k]
        parts[f"image{i}"], K = small(images.get(view.name, view.image), view.K)
        parts[f"camera{i}"] = np.hstack([K, view.R, view.t[:, None]])
    np.savez_compressed(
        path,
        names=np.array([views[k].name for k in keep]),
        display_to_world=display_to_world,
        fit_error=error,
        **parts,
    )


def main(argv: list[str]) -> int:
    from ai import surface, textured_ar

    module, sys.argv = argv[0], [argv[0], *argv[1:]]
    seen: dict = {"images": {}}

    def wrap(owner, name, after=None, step=None):
        original = getattr(owner, name)

        def call(*args, **kwargs):
            if step:
                stage(step)
            result = original(*args, **kwargs)
            if after:
                after(args, result)
            return result

        setattr(owner, name, call)

    def baked(args, _):
        seen["views"], seen["baked"] = args[0], np.array(args[1])

    def ran(_, result):
        if result[1] is not None:
            seen["world"] = surface.to_world(result[1])

    def painted(args, _):  # outline engines bake from photos without their background
        seen["images"][args[0].name] = args[0].image

    def placed(args, result):
        seen["display"] = np.array(result[0])

    wrap(surface, "sparse", step="align")
    wrap(surface, "depth_maps", step="shape")
    wrap(surface, "bake", baked, "texture")
    wrap(surface, "run", ran)
    wrap(textured_ar, "place", placed, "package")
    try:  # a pinned engine folder holds only the engines of its own commit
        from ai import outline_hull

        wrap(outline_hull, "carve", step="shape")
        wrap(outline_hull, "_food_only", painted)
    except ImportError:
        pass
    try:
        from ai import plate_orbit

        wrap(plate_orbit, "observe", step="align")
        wrap(plate_orbit, "hull_mesh", step="shape")
    except ImportError:
        pass
    # an engine module that runs as __main__ cannot be wrapped, only the libraries that it calls
    for library, name, step in (
        ("pycolmap", "extract_features", "align"),
        ("ai.food_cut", "model_tracks", "shape"),
    ):
        try:
            wrap(importlib.import_module(library), name, step=step)
        except (ImportError, AttributeError):
            pass
    code = 0
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=False)
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
    if code == 0 and "display" in seen and "views" in seen:
        world = seen.get("world", seen["baked"])
        if len(world) == len(seen["display"]):
            matrix, error = similarity(seen["display"], world)
            size = float(np.linalg.norm(np.ptp(world, axis=0)))
            folder = next((Path(a) for a in argv if (Path(a) / "summary.json").is_file()), None)
            if folder and error < 1e-3 * size:
                write(folder / "trace.npz", seen["views"], seen["images"], matrix, error / size)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
