"""Manual photo-profile preview. No estimated cameras or measured geometry."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from scripts.surface import package


def mesh(image, rings):
    import cv2
    import numpy as np

    rows = np.asarray(rings, dtype=float)
    if (
        rows.ndim != 2
        or rows.shape[1] != 6
        or not 4 <= len(rows) <= 100
        or not np.isfinite(rows).all()
    ):
        raise ValueError("Invalid landmarks")
    heights, radii, cx, width, edge, front = rows.T
    if (
        np.any(np.diff(heights) >= 0)
        or radii[0] != 0
        or radii[-1] != 0
        or np.any(radii[1:-1] <= 0)
        or np.any(width < 0)
    ):
        raise ValueError("Invalid contour")
    count = 96
    angle = np.linspace(-np.pi, np.pi, count + 1)
    x, z = np.sin(angle), np.cos(angle)
    x[0] = x[-1] = 0
    vertices = []
    uv = []
    faces = []
    for i, (h, r) in enumerate(zip(heights, radii, strict=True)):
        for j in range(count + 1):
            vertices.append([r * x[j], h, r * z[j]])
            uv.append([j / count, 1 - i / (len(rows) - 1)])
            if i and j:
                d = len(vertices) - 1
                a = d - count - 2
                if i > 1:
                    faces.append([a, d - 1, a + 1])
                if i < len(rows) - 1:
                    faces.append([a + 1, d - 1, d])
    # Bake only the sampled surface. Repeat the visible side on the unseen back.
    theta = np.linspace(-np.pi, np.pi, 1024)
    u = cx[:, None] + width[:, None] * np.sin(theta)
    v = edge[:, None] + (front - edge)[:, None] * np.abs(np.cos(theta))
    if u.min() < 0 or u.max() >= image.shape[1] or v.min() < 0 or v.max() >= image.shape[0]:
        raise ValueError("Outside photo")

    def expand(grid):
        y = np.linspace(0, len(rows) - 1, 1024)[:, None]
        index = np.minimum(y.astype(int), len(rows) - 2)
        return ((1 - y + index) * grid[index[:, 0]] + (y - index) * grid[index[:, 0] + 1]).astype(
            "float32"
        )

    atlas = cv2.remap(image, expand(u), expand(v), cv2.INTER_LINEAR)
    return dict(
        positions=np.array(vertices), faces=np.array(faces), uvs=np.array(uv), texture=atlas
    )


def build(photo, recipe, out, ident):
    import cv2
    import numpy as np

    raw = photo.read_bytes()
    digest = sha256(raw).hexdigest()
    if recipe["sha256"] != digest:
        raise ValueError("Landmarks belong to a different image")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    surface = mesh(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), recipe["rings"])
    summary = dict(
        inputs=[dict(name=photo.name, sha256=digest)],
        registered=0,
        texture={"coverage": None},
        options=recipe,
    )
    out.mkdir()
    manifest = package(
        surface,
        summary,
        out,
        ident=ident,
        title="Burger · estimated profile",
        data_class="preview",
        source=recipe["source"],
        note="Manual contour from one photo. Back repeats front. No measured size or camera poses.",
        level="burger-profile-v1",
    )
    if not manifest["mesh"]["parity"]["ok"]:
        raise ValueError("Export mismatch")
    summary["package"] = manifest
    (out / "summary.json").write_text(json.dumps(summary, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    build(
        Path(sys.argv[1]),
        json.loads(Path("profile.json").read_bytes()),
        Path(sys.argv[2]),
        sys.argv[3],
    )
