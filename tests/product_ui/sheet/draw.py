"""Drawn photos of the printed sheet with known cameras, for the browser's sheet reader.

    python tests/product_ui/sheet/draw.py <new folder>
    python tests/product_ui/sheet/draw.py --walk <new folder>
    python tests/product_ui/sheet/draw.py --layout

The second form writes ``<azimuth>-<elevation>.jpg`` for a quarter of the way around the dish, as an
upright phone sees it. The third renews ``layout.json`` beside this file, which the unit tests compare
with the browser's own copy of the sheet. The first writes ``<name>.gray`` (raw bytes) and ``truth.json`` with the true places and what OpenCV and
``capture.sheet`` read from the same pictures. No real photo is used.
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "integration" / "e06")]

import cv2  # noqa: E402
import frames  # noqa: E402

from capture import sheet  # noqa: E402
from tests import capture_scene as scene  # noqa: E402


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cam, page = scene.camera(1280, 960, 1000.0), scene.texture(scene.JOIN)
    rng, photos, seen = np.random.default_rng(5), {}, {}
    for i in range(24):
        el = (32, 52, 24, 68)[i % 4] + rng.uniform(-3, 3)
        R, t = scene.look(i * 37 % 360, el, rng.uniform(430, 560), roll=rng.uniform(-12, 12))
        name, image = f"{i:02}", scene.photo(page, cam, R, t, blur=0.5 * (i % 3), seed=i)
        light = np.linspace(0.45, 1.0, image.shape[1]) if i % 5 == 4 else 1.0
        image = np.clip(image * light, 0, 255).astype(np.uint8)  # a shadow from one side
        (out / f"{name}.gray").write_bytes(image.tobytes())
        place, seen[name] = frames.station(R, t), sheet.detect(image)
        photos[name] = dict(az=place.az, el=place.el, distance=place.distance)
    solved = sheet.solve(seen, cam.size)
    for name, photo in photos.items():
        photo["corners"] = {m: q.tolist() for m, q in seen[name].items()}
        pose = solved.poses.get(name)
        place = pose and frames.station(pose.R, pose.t)
        photo["opencv"] = place and dict(az=place.az, el=place.el, distance=place.distance)
    data = dict(width=cam.size[0], height=cam.size[1], focal=1000.0, photos=photos)
    (out / "truth.json").write_text(json.dumps(data), "ascii")


def layout() -> dict:
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, sheet.DICTIONARY))
    art = [cv2.aruco.generateImageMarker(dictionary, i, 6)[1:5, 1:5] > 0 for i in range(50)]
    return dict(
        version=sheet.VERSION,
        centres={m: list(c) for m, c in sheet.CENTRES.items()},
        bits=[int("".join("01"[int(b)] for b in a.ravel()), 2) for a in art],
        markerMm=sheet.MARKER_MM,
    )


def walk(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cam, page = scene.camera(720, 960, 900.0), scene.texture(scene.JOIN)
    for azimuth in range(0, 95, 5):
        for elevation in (30, 40, 50):
            R, t = scene.look(azimuth, elevation, 470.0)
            image = scene.photo(page, cam, R, t, blur=0.4, seed=azimuth * 100 + elevation)
            cv2.imwrite(str(out / f"{azimuth}-{elevation}.jpg"), image)


if __name__ == "__main__":
    if sys.argv[1] == "--walk":
        walk(Path(sys.argv[2]))
    elif sys.argv[1] == "--layout":
        text = json.dumps(layout(), indent=1) + "\n"
        Path(__file__).with_name("layout.json").write_text(text, "ascii", newline="\n")
    else:
        main(Path(sys.argv[1]))
