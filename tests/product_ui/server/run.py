"""Codex's product server on a throwaway folder, for tests/product_ui/server.

Accounts, storage, photo checks, sockets and jobs are the real code. Only the 3D engine is a
stand-in, because a real build takes minutes: it returns a sample model that says nothing about
reconstruction, and its geometry check passes without looking at anything. A fourth engine takes
its photos from a slow walk, because no engine of the server does yet. Usage: python run.py FOLDER PORT
"""

import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO), str(REPO / ".local" / "product" / "deps")]
SAMPLE = REPO / "frontend" / "product" / "public" / "demo" / "models" / "pizza"


def stand_in(folder, level, trial, images):
    time.sleep(2.5)
    if level == "colmap-surface-v2":
        trial.update(status="failed", reason="insufficient_linked_views")
        return
    output = folder / level / "output"
    output.mkdir(parents=True)
    for ext in (".glb", ".usdz"):
        shutil.copyfile(SAMPLE.with_suffix(ext), output / ("sample" + ext))
    trial.update(status="succeeded", model="sample", metrics={"triangles": 1})


if __name__ == "__main__":
    import uvicorn

    import backend.product_engines as engines

    engines.PRODUCT["colmap-surface-v1"] = engines.PRODUCT["colmap-surface-v2"] | dict(
        minimumPhotos=6, recommendedPhotos=10, walk=dict(secondsBetweenPhotos=0.5, longestSide=1280)
    )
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
