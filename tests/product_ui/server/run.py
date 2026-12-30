"""Codex's product server on a throwaway folder, for tests/product_ui/server.

Accounts, storage, photo checks, sockets and jobs are the real code. Only the 3D engine is a
stand-in, because a real build takes minutes: it returns a sample model that says nothing about
reconstruction, and its geometry check passes without looking at anything. One more engine takes its
photos from a slow walk of only ten photos and reads a size card. The size it finds is made up: what
the server does with a size is real, the measuring is not. Usage: python run.py FOLDER PORT
"""

import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO), str(REPO / ".local" / "product" / "deps")]
SAMPLE = REPO / "frontend" / "product" / "public" / "demo" / "models" / "pizza"


def stand_in(folder, level, trial, images):
    from backend.playground import cancelled

    # Names its steps the way ai/engine_trace.py does, and lets the server read them.
    for name in ("align", "shape", "texture"):
        (folder / level).mkdir(parents=True, exist_ok=True)
        (folder / level / "stage.txt").write_text(name, "ascii")
        cancelled.get()()
        time.sleep(0.9)
    if level == "colmap-surface-v2":
        trial.update(status="failed", reason="insufficient_linked_views")
        return
    output = folder / level / "output"
    output.mkdir(parents=True)
    for ext in (".glb", ".usdz"):
        shutil.copyfile(SAMPLE.with_suffix(ext), output / ("sample" + ext))
    trial.update(status="succeeded", model="sample", metrics={"triangles": 1})


def made_up_size(output, glb, side_mm, marker_id=0):
    size = [round(side_mm * share, 4) for share in (0.005, 0.0046, 0.001)]
    return dict(status="estimated", dimensions_m=size, spread=0.004, display_factor=1.0)


def same_files(glb, factor, folder, name):
    for ext in (".glb", ".usdz"):
        shutil.copyfile(SAMPLE.with_suffix(ext), folder / (name + ext))


if __name__ == "__main__":
    import uvicorn

    import ai.real_size

    os.environ["MENUAR_E06"] = "1"  # the optional research results and advice

    import backend.product_engines as engines

    engines.PRODUCT["colmap-surface-v1"] = engines.PRODUCT["colmap-surface-v2"] | dict(
        minimumPhotos=6,
        recommendedPhotos=10,
        walk=dict(secondsBetweenPhotos=0.5, longestSide=1280),
        sizeCard=dict(markerId=0, sideMm=50),
    )
    ai.real_size.measure_run, ai.real_size.resize = made_up_size, same_files
    engines.ENGINES = tuple(engines.PRODUCT)  # before the other modules read it

    import backend.product_rebuild
    from backend.product_engines import unverified
    from backend.product_server import create_app

    backend.product_rebuild.run_engine = stand_in
    backend.product_rebuild.verify_geometry = lambda folder, level, trial: (
        unverified("x") | {"status": "passed", "reason": None, "reasons": []}
    )
    root, port = Path(sys.argv[1]), int(sys.argv[2])
    uvicorn.run(
        create_app(root),
        host="127.0.0.1",
        port=port,
        ws="websockets",
        ws_max_size=4096,
        log_level="warning",
    )
