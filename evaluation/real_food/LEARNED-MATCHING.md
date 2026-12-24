# Learned matching (ALIKED + LightGlue) against COLMAP SIFT (18 December 2026)

**Question.** Do pretrained ALIKED keypoints with LightGlue matching link the owner burger photos
(0 models with COLMAP v1) and a better-covered burger, without losing bread and olives?

**Answer:**

- **The owner burger is still not fixed.** ALIKED + LightGlue gives no model from the 6 tray
  photos or from all 8 photos at COLMAP's default settings. With 4,096 keypoints it links 3 of 6
  tray photos, but all 50 points lie on the printed feather of the tray, none on the burger. It
  did not falsely link the photo of the other burger, unlike guided SIFT.
- **Bread and olives stay at 14/14.** On the original olive frames it links 14/14 where v1 links
  5/14, like guided SIFT. Its camera poses agree with guided SIFT within 1.4°. It gives fewer
  points than guided SIFT (2,355–3,503 against 4,228–5,765) and a higher reprojection error
  (1.0–1.4 px).
- **It is far slower on this CPU.** One 14-photo bread run takes 948 s, against 31 s for v1 and
  132 s for guided SIFT. With 4,096 keypoints, one set takes about 46 minutes.
- **On a better burger capture, registration is not trustworthy.** NU FOOD cheese and fish
  burgers have 24 regular views. COLMAP v1 and guided SIFT give 0 models. ALIKED links all 24
  photos, but only 9 to 14 of 23 camera steps have the expected size (about 30°). The result also
  changes with the RANSAC seed. These are plastic replicas, so they are an auxiliary control, not
  real-food evidence.

Raw values: [`learned-matching-2026-12-18.json`](learned-matching-2026-12-18.json). Code:
[`scripts/learned_matching.py`](../../scripts/learned_matching.py) at `af2a7f3`.

## Method

The PyPI PyCOLMAP 4.2.1 wheel lists ALIKED and LightGlue but aborts ("requires ONNX support").
`scripts.learned_matching` runs COLMAP's own ONNX exports from its 3.13.0 release (SHA-256
checked against the digests in PyCOLMAP) with ONNX Runtime 1.32.0. It follows COLMAP's
`aliked.cc` and `lightglue.cc` processing. It writes keypoints and matches to a COLMAP database.
PyCOLMAP's geometric verification and the v1 mapper (one thread, seed 42) do the rest. The
owner released the weights for this experiment.

| Config | Settings |
| --- | --- |
| aliked-lg | COLMAP defaults: 1,600 px, at most 2,048 keypoints, keypoint score at least 0.2, match score at least 0.1 |
| aliked-lg-4k | the same, with at most 4,096 keypoints |
| aliked-lg-low | keypoint score at least 0.05 (for small or dark photos; NU FOOD keeps about 190 keypoints at 0.2) |

Every input is the same as in the [matching sweep](MATCHING-SWEEP.md) (byte-identical after
`prepare`). NU FOOD views 1–24 (the low and mid rings) were converted from PNG to JPEG (quality
95) before `prepare`. The SIFT rows were rerun on this host and reproduced the L15 values.

## Results

Largest model: registered photos, distinct views, points and mean reprojection error.

| Set | v1 (SIFT) | guided (SIFT) | aliked-lg | aliked-lg-4k | aliked-lg-low |
| --- | --- | --- | --- | --- | --- |
| olives (frames 24–76) | 5/14 · 4 · 1,214 · 0.45 px | 14 · 7 · 4,228 · 1.18 px | **14 · 7 · 2,355 · 1.27 px** | — | — |
| bread (frames 24–76) | 14/14 · 7 · 2,749 · 0.67 px | 14 · 7 · 5,322 · 1.00 px | 14 · 7 · 2,486 · 1.03 px | — | — |
| olives-wide | 14/14 · 13 · 1,978 · 0.65 px | 14 · 13 · 5,245 · 1.17 px | 14 · 13 · 3,503 · 1.40 px | 14 · 13 · 5,134 · 1.49 px | — |
| bread-wide | 14/14 · 13 · 2,265 · 0.72 px | 14 · 13 · 5,765 · 0.98 px | 14 · 13 · 3,286 · 1.16 px | 14 · 13 · 5,126 · 1.28 px | — |
| burger-tray (owner) | 0 models | 6/6 · 1,037 (on tray) | 0 models | 3/6 · 50 (on tray) | 0 models |
| burger-all (owner, 2 scenes) | 0 models | 7/8 (**1 false**) | 0 models | not run | 0 models |
| NU FOOD cheese burger (replica) | 0/24 | 0/24 | 24/24 · 499 (14/23 steps plausible) | — | 24/24 · 826 (10/23) |
| NU FOOD fish burger (replica) | 0/24 | 0/24 | 3/24 · 68 | — | 24/24 · 864 (9/23) |

Time for bread (frames 24–76), with at most one other single-thread job running: v1 31 s,
guided 132 s, aliked-lg 948 s (extraction 68 s, matching 865 s, mapping 15 s). The other runs
shared a 4-core container with up to 4 jobs; aliked-lg-4k took 2,737–2,888 s per set.

## Checks on correctness

- **Repeatability.** Keypoints and matches are byte-identical between runs. Verification without
  a fixed RANSAC seed changed 46 of 91 inlier sets on bread, so the code now uses seed 42. Every
  learned row above was re-verified and re-mapped from its stored matches. Three seeded bread
  runs gave the same PLY.
- **Poses against guided SIFT.** For all 14 photos, the rotation from the first photo differs by
  at most 0.15° (bread), 1.38° (olives), 0.63° (bread-wide) and 0.96° (olives-wide).
- **NU FOOD camera path.** Consecutive views should turn by about 30°. The 24/24 models contain
  steps from 2° to 127°. Before seeding, the same matches gave the cheese burger 7/24 and the fish
  burger (low) 24/24 with 1,017 points. Likely causes are the near-symmetric bun and the plain
  black background.
- **Owner burger points.** The 50 points of the 3-photo model lie on the printed feather of the
  tray. ALIKED did not link `06.jpg` (another burger), which guided SIFT linked falsely.

## What this means

1. Learned matching is not a fix for the owner burger photos. As in L15, they need a systematic
   capture (one burger, 12–24 views, two heights, a textured non-glossy mat).
2. On the Nutrition5k dishes it is as reliable as guided SIFT, with fewer points and 7 times the
   time on CPU. Guided SIFT stays the better opt-in for hard sets on this hardware.
3. A registered-photo count is not enough. A check of the camera path (or a known capture
   pattern) is needed before a model is trusted, especially for symmetric food on plain
   backgrounds.

## Limits

- CPU only, single thread; a GPU build of COLMAP with ONNX would be much faster and was not
  tested. The preprocessing follows COLMAP's source but is a reimplementation, not COLMAP's
  binary path.
- Three real foods plus two replica burgers; no reference geometry. Food versus plate share was not
  measured.
- `burger-all` with 4,096 keypoints was not rerun after the first attempt ran out of memory.
- No mesh, texture, AR or scale test on the new models.
