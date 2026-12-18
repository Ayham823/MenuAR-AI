# Textured surface v2 (`colmap-surface-v2`): realism and real size

Same CPU pipeline as [v1](SURFACE-V1.md), plus a realism layer
([`ai/surface_realism.py`](../../ai/surface_realism.py)). `--version v1` still reproduces the
recorded v1 GLB byte for byte. All numbers: [`nutrition5k-surface-v2.json`](nutrition5k-surface-v2.json).

Data: the same 14 Nutrition5k `dish_1550710715` bread photos as COLMAP v1 and surface v1 (all
input SHA-256 match). Class `public_real_food`; not the owner's capture, not independently rerun.

## What v1 got wrong (found on these photos)

| Defect | v1 | v2 |
|---|---|---|
| Side walls dropped from UV seams (hidden walls inside the food) | ~1,776 seam edges, 1,820 non-manifold edges | walls only from the welded outline; 0 non-manifold before walls |
| Small holes in the top surface | 99 holes, each a pit down to the table | 112 closed before UV unwrapping (photo-textured), 2 large ones left open |
| Side wall texture | one rim pixel stretched to the floor (streaks) | own texture strip: rim colour, blurred along the edge, darkened by occlusion |
| Saw-tooth outline | yes | outline smoothed along the loop |
| Dish in separate pieces | keeps only the largest piece (seen with a marker in view: one slice of two) | keeps every piece with ≥ 25 % of the largest area |

## Results (same 14 photos)

| | v1 | v2 |
|---|---|---|
| Triangles (of which invented walls) | 35,935 (7,518) | 31,897 (2,934) |
| Held-out PSNR, protocol recorded for v1 (photos 00 / 09 / 13) | 27.04 / 26.93 / 27.06 dB | **32.99 / 32.12 / 31.83 dB** |
| Held-out PSNR, top surface only (00 / 04 / 09 / 13, mean) | 34.14 dB | 34.11 dB, ~3 % more pixels covered |
| Material | photo colour, constant roughness 0.85 | photo colour + ORM map: ambient occlusion and roughness |
| GLB / USDZ | 1.37 MB / 3.04 MB | 1.46 MB / 3.07 MB |
| CPU time (one thread, fresh run) | 216 s (run alone) | 331 s (two runs in parallel; realism layer 13 s) |
| Repeat | byte-identical | two fresh runs byte-identical |

- The gain under the v1 protocol comes from geometry: no pits and no seam walls to show wrong
  colours. The top-surface colour itself is unchanged (34.1 dB both); a 4096 px texture gave
  the same 34.11 dB, so the texture stays 2048 px (smaller download on the phone).
- **Occlusion** is computed from the geometry (64 upward directions, table plane as occluder):
  mean 0.90 on the top surface, 0.37 on the walls. **Roughness** is a heuristic from how much a
  texel's brightness changes between photos (0.55 glossy … 0.92 matte, mean 0.85); it has no
  ground truth.
- No normal map: a bump map guessed from the photo would be unverified and tangent conventions
  differ between Scene Viewer and Quick Look.
- Packages: Khronos glTF validator 0 errors, 0 warnings; USD 26.11 with all 30 validators
  0 errors, roughness and occlusion wired to the ORM map. The phone AR page serves both files
  with the manifest hashes. The in-app 3D viewer applies the occlusion map.

## Real size from the 50 mm marker

No marker is visible in these photos, so the package stays `display_only`. To test the metric
path on real cameras, a 50 mm ArUco sheet was **drawn** on the table into the 14 real photos with
the recovered cameras and lens distortion, and the full pipeline was rerun from scratch:
marker found in 14/14 photos, scale error **+0.33 %** with default corners and **+0.13 %**
with sub-pixel corners (now the default; side spread 0.36 %). This is semi-synthetic (no print
error, real lighting or blur). A real capture with the printed marker is still required.

## Evidence

Private project files `surface-v2/2026-12-18/`: packages and manifests, run summaries, texture
and ORM images, held-out scores, the marker check (edited photos preview, truth, scripts, result)
and renders (v1 vs v2 under PBR lighting, in-app viewer, marker run before and after the piece fix).

```text
uv run --locked --no-sync python -m scripts.surface build <14-prepared-photos> <new-folder> \
    --id n5k-1550710715-surface-v2 --class real_reconstruction --source "Nutrition5k ..." --note "..."
```
