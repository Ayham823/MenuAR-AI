# Paired food-mask comparison

Runs v1 and four mask placements (`--method` picks the mask method) on one fixed JPEG folder with the v1 engine preset pinned to one
thread (the two-thread mapper registered 10–14 of the same 14 views across repeats). Writes the
originals, prepared inputs, both masks, every engine run, the post-filtered PLYs, GLB/USDZ
packages, per-view detection figures, contact sheets and `comparison.json` into a new folder.

Metrics per configuration and repeat: registered views, points, reprojection error, engine,
mask and filter seconds, point labels against the automatic masks, and, with `--reference`,
detections on food / plate / off-plate and food grid coverage against independent polygons.
Labels from the automatic masks are circular for the masked variants; use the reference numbers
for leakage and coverage claims. `--masks-only` scores masks without COLMAP. Results: `evaluation/real_food/FOOD-MASK-V2.md`.
