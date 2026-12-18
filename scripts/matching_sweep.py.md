# Matching sweep (`scripts.matching_sweep`)

Runs the COLMAP v1 recipe (`scripts.engines sfm --cpu-profile --threads 1`: SIFT 2,048 features,
1,200 px, exhaustive matching, SIMPLE_RADIAL, one camera, seed 42) next to stronger SIFT matching
settings on the same prepared photos. Only PyCOLMAP's own SIFT is used; no learned weights.

```text
uv run --locked --no-sync python -m scripts.matching_sweep --images <prepared input> \
    --out <new folder> [--config v1 --config guided ...]
```

Each config writes `<out>/<config>/summary.json` (input SHA-256s, settings, verified pairs,
every model with its photos, points, reprojection error, track length, **distinct views** and PLY
SHA-256, plus timings) and `<out>/sweep.json`. *Distinct views* counts registered photos whose
direction around the scene differs by at least 0.5°, so photos from the same spot count once.

Results and limits: [MATCHING-SWEEP.md](../evaluation/real_food/MATCHING-SWEEP.md).
