# Matching sweep on olives, burger and bread (18 December 2026)

**Question.** Can stronger matching link more photos on the hard dishes (olives 5/14, owner
burger 0 models) without losing what bread already has?

**Answer:**

- **Olives were mainly a frame-selection problem.** In the 14 frames used so far (24–76), the
  first 8 frames show the same view: the camera only starts to move at about frame 52. v1 links
  only 4 distinct views there. With 14 frames from the moving part of the same video (54–132),
  **unchanged v1 links 14/14 olive photos in one model (13 distinct views, 1,978 points)**.
- **Guided matching is the best matching change.** On the original olive frames it links 14/14
  (7 distinct views, the same motion as bread), with 4,228 points. It costs about 4 times v1's
  time and doubles the reprojection error (about 1.0–1.2 px). It never cost a bread photo.
- **The burger is not fixed.** Guided matching links all 6 tray photos, but nearly all points
  lie on the printed tray, not on the burger. With all 8 photos, it also links a photo of a
  **different** burger on the bare table: a false registration. Usable burger 3D still needs a
  proper capture.

Raw values: [`matching-sweep-2026-12-18.json`](matching-sweep-2026-12-18.json).
Code: [`scripts/matching_sweep.py`](../../scripts/matching_sweep.py) at `aec04c1`.

## Inputs

| Set | Photos | Source |
| --- | --- | --- |
| olives / bread | 14 | Nutrition5k `dish_1551489812` / `dish_1550710715`, camera A, frames 24–76 step 4. Byte-identical to the food-mask v2 inputs. |
| olives-wide / bread-wide | 14 | Same videos, frames 54–132 step 6 (new frame choice) |
| burger-tray | 6 | Owner photos of level L12 (WhatsApp, no EXIF), private |
| burger-all | 8 | The 6 tray photos and 2 photos of another burger on a wood table |

Every run used PyCOLMAP 4.2.1 with SIFT only and no learned weights. Each run used one thread and
mapper seed 42, and every input was prepared with `backend.level_generation.prepare`. `v1` is the
`scripts.engines sfm --cpu-profile --threads 1` recipe. **Distinct views** counts registered
photos at least 0.5° apart around the scene. A "14/14" with 7 distinct views means that half of
the photos repeat a viewpoint.

| Config | Change against v1 |
| --- | --- |
| feat8k | 8,192 SIFT features instead of 2,048 |
| res1600 | feat8k at 1,600 px instead of 1,200 |
| dsp-affine | feat8k with domain-size pooling and affine shape |
| guided | feat8k with guided matching (re-matching along the epipolar lines) |
| stationary | feat8k, dropping matches that do not move |
| relaxed | feat8k with lower inlier limits for verification, initialisation and registration |
| sequential | feat8k with sequential pairs only (overlap 5, quadratic) |
| dsp-guided(-1600), full | combinations (full = dsp-affine + guided + relaxed) |

## Results

Largest model: registered photos, distinct views, points, mean reprojection error and total time.

| Set | v1 | feat8k | res1600 | dsp-affine | **guided** | relaxed | sequential |
| --- | --- | --- | --- | --- | --- | --- | --- |
| olives | 5/14 · 4 · 1,214 · 0.45 px · 25 s | 9 · 6 · 2,245 | 12 · 7 · 2,873 | 13 · 6 · 2,829 · 0.75 px · 74 s | **14 · 7 · 4,228 · 1.18 px · 106 s** | 9 · 6 · 2,245 | 10 · 3 · 1,205 |
| bread | 14/14 · 7 · 2,749 · 0.67 px · 29 s | **11** · 4 · 2,916 | 14 · 7 · 3,192 | 14 · 7 · 4,893 · 0.75 px · 83 s | 14 · 7 · 5,322 · 1.00 px · 119 s | 14 · 7 · 3,351 | 14 · 7 · 2,489 |
| olives-wide | **14/14 · 13 · 1,978 · 0.65 px · 37 s** | — | 14 · 13 · 2,155 | 14 · 13 · 3,348 | 14 · 13 · 5,245 · 1.17 px · 86 s | — | — |
| bread-wide | 14/14 · 13 · 2,265 · 0.72 px · 32 s | — | 14 · 13 · 2,593 | 14 · 13 · 4,122 | 14 · 13 · 5,765 · 0.98 px · 101 s | — | — |
| burger-tray | 0 models | 0 | 0 | 0 | 6/6 · 6 · 1,037 · 0.93 px · 83 s | 3 · 3 · 90 | 0 |
| burger-all | 0 models | 0 | 0 | 0 | 7/8 · 7 · 1,089 (**1 false**) | 2 · 2 · 16 | 0 |

Other configs: on olives, `stationary` gave 5/14 and `dsp-guided`/`full` gave 14/14 (7 distinct,
5,210 points, 1.21 px, 166–200 s, 3 models). On bread, `dsp-guided` gave 14/14 (6,206 points,
191 s). `dsp-guided-1600` added points (9,195 on olives) at 392–539 s. On the burger, `full` behaved like
`guided` (6/6 tray, 7/8 with the same false photo). `dsp-guided` linked 6/6 tray and 6/8 without
the false photo, and `dsp-guided-1600` linked 6/6 tray but only 3/8.

Repeat runs of olive and bread `guided` and `dsp-affine` gave byte-identical PLYs. At the
committed code, olive v1 (5/14, 1,214 points) and olives-wide v1 (14/14, 1,978 points)
reproduced exactly.

## Checks on correctness

- **Camera path.** On the olive guided model, the camera turns 0, 0, 0, 0, 0, 0, 0, 0.1, 1.6,
  3.9 … 10.4° over the 14 frames. The bread v1 model shows the same rig motion (0 … 0.1, 2.0 …
  11.9°). On olives-wide, the angle rises steadily from 0 to 32°, like bread-wide (0 to 34°).
- **Where the burger points are.** Drawing the points on the tray photos shows them on the
  printed feather and the mesh of the tray. Almost none are on the bun. The L12 food boxes include
  tray around the burger, so the 22% of detections inside them is an upper bound.
- **False registration.** In burger-all, `guided` and `full` added photo `06.jpg` (wood_01, a
  pastrami burger on the bare table). It shares 124 points with `02.jpg` (tray_03) through sesame
  seeds and wood grain. These are two different scenes, so that pose is wrong.

## What this means

1. For video input, choose frames from the part of the video where the camera moves. Drop
   near-duplicate frames before reconstruction, and report distinct views as well as photo
   counts. This change alone fixed olives with the v1 engine.
2. Guided matching can be an opt-in for hard photo sets. It needs a check that the linked photos
   come from one scene, because it can join unrelated photos with repeated texture.
3. More features alone is not safe: `feat8k` lost 3 bread photos.
4. Owner burger photos need a systematic capture (a static scene, 12–24 views, one burger), as in
   the L12 capture request. No matching setting here produced burger structure.

## Limits

- One rig and three foods. The Nutrition5k videos rotate the dish in front of a fixed camera, and
  the reconstruction treats that as a static scene.
- Food versus plate share for the new olive models was not measured. No reference polygons exist
  for olives.
- Pretrained learned matching (ALIKED, LightGlue) is available in PyCOLMAP 4.2.1 but needs
  model weights. It was not tested, because weight use needs its own release.
- Times are from a 4-core cloud container that ran up to 4 sweeps at once.
- No mesh, texture, AR or scale tests were run on the new models.
