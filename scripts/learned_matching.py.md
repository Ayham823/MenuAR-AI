# Learned matching (`scripts.learned_matching`)

Runs ALIKED (N16-rot) keypoints and ALIKED-LightGlue matches, then PyCOLMAP's own geometric
verification and the v1 incremental mapper (SIMPLE_RADIAL, one camera, one thread, seed 42), on
the same prepared photos as [`scripts.matching_sweep`](matching_sweep.py.md).

The PyPI PyCOLMAP 4.2.1 wheel names ALIKED and LightGlue but is built without ONNX and aborts.
This script runs COLMAP's own ONNX exports with ONNX Runtime and repeats COLMAP's pre- and
post-processing (RGB in [0, 1], edge padding to 32 px, keypoint scores >= 0.2, LightGlue scores
>= 0.1, pixel-centre offsets). The weights are not committed:

```text
mkdir <weights>
curl -L -o <weights>/aliked-n16rot.onnx https://github.com/colmap/colmap/releases/download/3.13.0/aliked-n16rot.onnx
curl -L -o <weights>/aliked-lightglue.onnx https://github.com/colmap/colmap/releases/download/3.13.0/aliked-lightglue.onnx
uv sync --locked --group engines --group learned-matching
uv run --locked --no-sync python -m scripts.learned_matching --images <prepared input> \
    --weights <weights> --out <new folder> [--config aliked-lg --config aliked-lg-4k]
```

The script refuses weights whose SHA-256 differs from the digests compiled into PyCOLMAP 4.2.1.
`aliked-lg` uses COLMAP's defaults (1,600 px, 2,048 keypoints); `aliked-lg-4k` keeps 4,096.
Each config writes `<out>/<config>/summary.json` in the matching-sweep layout plus keypoint and
raw match counts. One run of 14 photos at 1,600 px peaks at about 3.5 GB of memory.

Results and limits: [LEARNED-MATCHING.md](../evaluation/real_food/LEARNED-MATCHING.md).
