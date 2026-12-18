# Textured surface v1 (`colmap-surface-v1`) on public real food

First version that turns food photos into a **surface with a photo texture** that rests on
the table in AR, instead of a sparse point cloud. CPU only, one thread, deterministic.
Code: [`ai/surface.py`](../../ai/surface.py), [`ai/textured_ar.py`](../../ai/textured_ar.py),
command [`scripts.surface`](../../scripts/surface.py.md). All numbers:
[`nutrition5k-surface-v1.json`](nutrition5k-surface-v1.json).

Data: Nutrition5k `dish_1550710715` (bread, CC BY 4.0), the same source stream as
[COLMAP v1](COLMAP-VERSIONED-V1-WINDOWS.md) (`camera_A.h264` sha256 `ce0a27c9…`).
Data class `public_real_food`; not the owner's capture and not independently verified.

## Results

| Run | Photos (arc) | Registered | Surface | Texture | GLB / USDZ | Held-out PSNR | CPU time |
|---|---|---|---|---|---|---|---|
| v1 sparse (reference) | 14 (12.5°) | 14 | 2,658 points, no surface | none | — | not applicable | — |
| **surface v1, same 14 photos** | 14 (12.5°) | 14 | 35,935 triangles | 2048 px, 99.97 % of texels seen | 1.37 MB / 3.04 MB | 26.9–27.1 dB | 358 s |
| surface v1, 27 photos | 27 (35°, camera A) | 27 | 29,747 triangles, fewer holes, curled crust complete | 2048 px, 99.97 % | 1.17 MB / 2.54 MB | 24.7–25.9 dB | 483 s |
| 4 cameras A–D | 87 | 64 in largest of 3 models | one slice only, many holes | camera colour casts | not packaged | — | **partial failure** |
| owner burger photos (L12) | 8 | 0 | — | — | — | — | **failed**: no initial pair |

- **Same inputs, better result.** On the exact 14 photos of v1 the model is now a closed,
  textured bread surface on the floor plane instead of floating points with plate and mat
  strays ([comparison](#evidence)). A repeated full run gave a byte-identical GLB.
- **Held-out appearance:** the texture is re-baked without photo *k*, the model is rendered
  from photo *k*'s camera and compared with that photo over the pixels it covers. In-sample
  scores are ~1 dB *lower* than held-out ones; not yet explained. The held-out photos have
  close neighbours, so this is not a wide novel-view test, and PSNR differs between runs
  because the covered pixels differ.
- **Packages:** Khronos glTF validator: 0 errors, 0 warnings. USD (usd-core 26.11, all 30
  `UsdValidation` validators incl. `UsdzPackageValidator`): 0 errors. GLB and USDZ hold the
  same triangles, UVs (≤ 1e-7) and texture bytes. In-browser viewer: textured surface ready in
  0.5 s in headless Chromium, no console errors.
- **Not measured:** physical size (no reference in these photos, so `display_only`), shape
  accuracy against ground truth, side walls (not photographed; closed straight down to the
  table and counted as `unobserved_side_wall_faces`), the plate (not modelled), behaviour
  on a real phone (owner test).

## Real size

`scripts.surface marker` prints an ArUco marker; with `--marker-mm` the corners are
triangulated from every photo that sees it. On a synthetic scene with exactly known cameras
the scale error is 0.12 % (`tests/test_surface.py`). It still needs a real capture with the
printed marker next to the plate before any size claim.

## What this does not fix

The 4-camera run shows that mixing differently exposed rig cameras breaks fusion and colour;
the owner burger photos still fail before any surface step (too little overlap, no EXIF).
Next: the owner's systematic capture (12–24 views, two heights, marker beside the plate) and
v2 food masks ([other thread](../../NEXT_WORK.md#next-ai-and-interface-slices)) applied
before depth fusion.

## Evidence

Private project files `surface-v1/2026-12-17/`: both packages with manifests, run summaries
(including the failed burger run), `compare_v1_surface.jpg` (v1 points vs. surface from the
same three viewpoints), held-out render vs. photo, and the 3D & AR page screenshot.

Reproduce (Linux or Windows, `uv sync --locked --group engines`):

```text
uv run --locked --no-sync python -m scripts.surface build <14-prepared-photos> <new-folder> \
    --id n5k-1550710715-surface-v1 --class real_reconstruction --source "Nutrition5k ..." --note "..."
```
