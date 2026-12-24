# Food masks v2 against COLMAP v1 on real Nutrition5k dishes

**Question.** Where does removing the plate and background help, without losing linked photos or
food detail?

**Answer so far:**

- Filter the points after a full-photo reconstruction. Do not mask features before matching.
- Use masks that start from the plate (`plate-contrast-v1`), not from the food colour.

On bread and broccoli, this v2 setting kept every photo v1 linked. It cut non-food detections
from 23.8% to 4.4% on bread and from 22.9% to 8.6% on broccoli. Food coverage changed by less
than 0.5 points. Masking before matching lost 4 of 14 bread photos with the same masks. On
olives, v1 itself links only 5 of 14 photos, so neither version is usable there.

## Inputs

All three dishes come from Nutrition5k ([dataset](https://github.com/google-research-datasets/Nutrition5k),
Thames et al., CVPR 2021, CC BY 4.0). Each uses camera A, frames 24, 28, …, 76, decoded with
OpenCV 4.12.0 (`opencv-python-headless==4.12.0.88`) on Linux and saved as JPEG quality 95. They
are prepared like v1 (`backend.level_generation.prepare`, 1600 px, quality 92).

| Dish | Food | Stream SHA-256 |
| --- | --- | --- |
| `dish_1550710715` | bread (dark brown) | `ce0a27c9…7ba7a` (same as v1 and L14) |
| `dish_1551226363` | broccoli (green) | `447c8f2c…c1e9e3` |
| `dish_1551489812` | olives (purple, glossy) | `6a9e74ed…1f71e1b` |

Per-frame digests are in each `comparison-*.json` under `sources`. The bread v1 result
(14/14, 2,749 points) matches the single-thread v1 run reported in the review of
[PR #231](https://github.com/Ayham823/MenuAR-AI/pull/231). The Windows decode in delivery
`2026-12-17.1` was not downloaded, so byte identity with it is not established.

## Method

Every configuration uses the same engine: PyCOLMAP 4.2.1, SIMPLE_RADIAL, one shared camera,
exhaustive SIFT with 2,048 features, mapper seed 42 and **one thread**. With two threads the same
v1 bread input linked 14, 11 and 10 photos in three repeats. With one thread, repeat runs gave
byte-identical PLYs for all five bread configurations.

[`ai/food_mask.py`](https://github.com/Ayham823/MenuAR-AI/blob/fcefebfe390f688f580b78aef34ea110bdb1d427/ai/food_mask.py) has two training-free CPU mask methods with no
weights:

- `hsv-edge-hull-v1` looks for warm, saturated pixels as food, then grows the plate around
  them.
- `plate-contrast-v1` finds the plate first. Food is anything inside it whose CIELAB chroma
  differs from the plate's, or that is much darker than the nearby plate.

Connected components and morphology are vectorised. Masks for 14 photos take 2.5–3.3 s, down
from 20.3 s in the first version, and the hsv masks are pixel-identical to it.

| Config | What changes |
| --- | --- |
| `v1` | Full photos (baseline). |
| `food_pre` / `plate_pre` | COLMAP feature masks (food, or food + plate) before matching. |
| `food_post` / `plate_post` | v1 reconstruction, then keep points whose detections fall mostly on food (or food + plate). |

Reference masks are coarse polygons traced by eye, independently of both methods. Bread has views
00, 10 and 13 ([file](food-mask-v2/reference-polygons.json)). Broccoli has views 00 and 13
([file](food-mask-v2/reference-polygons-broccoli.json)). Olives have none (about 30 small
items). **The polygons were traced by Claude, not by a person, and are pending owner review.**

The following measures use the detections tracked in the reference views:

- **Non-food:** detections off the food polygons.
- **Off-plate:** detections off both the food and plate polygons.
- **Coverage:** the share of 32 px food cells that hold at least one detection.

## Mask quality against the references

| Dish, view | hsv food IoU | plate-contrast food IoU (recall / precision) | plate-contrast food+plate IoU |
| --- | --- | --- | --- |
| bread 00 / 10 / 13 | 0.916 / 0.906 / 0.925 | 0.910 / 0.900 / 0.914 (0.96–0.97 / 0.93–0.94) | 0.929 / 0.963 / 0.954 |
| broccoli 00 / 13 | **0 / 0** (finds no food) | 0.872 / 0.848 (0.96–0.97 / 0.87–0.90) | 0.835 / 0.839 |

## Reconstruction results

| Dish, masks | Config | Linked | Points | Non-food | Off-plate | Food coverage | Time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bread | v1 | 14/14 | 2,749 | 23.8% | 14.9% | 0.891 | 35–38 |
| bread, hsv | food_pre | 14/14 | 2,088 | 3.1% | 0% | 0.876 | 48–49 |
| bread, hsv | food_post | 14/14 | 2,131 | 3.1% | 0% | 0.881 | 56–58* |
| bread, plate-contrast | food_pre | **10/14** | 1,280 | 4.2% | 0% | **0.546** | 37 |
| bread, plate-contrast | plate_pre | 14/14 | 2,110 | 8.2% | 0% | 0.879 | 41 |
| **bread, plate-contrast** | **food_post (v2)** | 14/14 | 2,200 | 4.4% | 0% | 0.888 | 38.7–40 |
| broccoli | v1 | 14/14 | 3,119 | 22.9% | 11.4% | 0.964 | 40–41 |
| broccoli, hsv | any | 0 food points or no model | — | — | — | 0 | — |
| broccoli, plate-contrast | food_pre | 14/14 | 2,441 | 8.3% | 0% | 0.959 | 39 |
| **broccoli, plate-contrast** | **food_post (v2)** | 14/14 | 2,601 | 8.6% | 0% | 0.961 | 45–47 |
| olives | v1 | **5/14** (4 fragments) | 1,214 | n/a | n/a | n/a | 33 |
| olives, plate-contrast | food_post | 5/14 | 614 | n/a | n/a | n/a | 36 |
| olives, plate-contrast | food_pre | 3/14 | 109 | n/a | n/a | n/a | 29 |

\* Includes the 20.3 s first-version masks. With the current masks that run would take about
38 s. Time covers masks for all photos, the engine and the post filter (0.2 s). The runnable v2
recipe reproduced both v2 rows exactly through `Generation`. Bread ran in 38.7 s and broccoli in
46.7 s, with the same 2,749/3,119 points before filtering and 2,200/2,601 after.

## Findings

1. **Where to apply the mask.** Applying the masks after reconstruction never cost a linked
   photo, because it keeps v1's cameras. Applying food-only masks before matching depends on
   the mask. It was fine with tight hsv bread masks but lost 4 photos and 38% of food coverage
   with the plate-contrast bread masks. Plate rim and markers help link the views. Pre-masking
   was faster by 2–9 s per run.
2. **Which mask method.** The food-colour method fails on non-brown food (broccoli: nothing
   found). The plate-first method gave IoU 0.85–0.91 on both dishes, at a cost of 1.3 points
   more leakage on bread (4.4% against 3.1%).
3. **Food + Plate.** It keeps the plate rim (140–188 plate points), which could serve as a scale
   or placement cue. For food alone it adds about 4–5 points of leakage.
4. **What masking cannot fix.** On olives, v1 already splits into fragments, and v2 only removes
   points from them. Glossy, repetitive items need better matching or capture (AI priority 2),
   not masking.

## Runnable v2

`colmap-sparse-v2-foodmask` (in [`backend/level_generation.py`](https://github.com/Ayham823/MenuAR-AI/blob/fcefebfe390f688f580b78aef34ea110bdb1d427/backend/level_generation.py)
and [`frontend/versions.py`](https://github.com/Ayham823/MenuAR-AI/blob/fcefebfe390f688f580b78aef34ea110bdb1d427/frontend/versions.py)) uses `plate-contrast-v1` masks with
`food_post`. Each receipt stores both masks per photo, the method and its parameters, filter
counts and flat `food_metrics` for the compare page.

All figures, masks, GLB/USDZ for every configuration and contact sheets are in the private project
files under `food-mask-v2/2026-12-17/<dish>-<method>/`. They are not committed because they are
derived frames. The `comparison-*.json` files here hold every number above.

## Limitations

- Three dishes, all on the same white Nutrition5k plate and rig. Pale food on a white plate and
  non-white or patterned plates are untested and expected to fail with `plate-contrast-v1`.
- The reference masks are coarse polygons traced by an AI, not human ground truth. Olives have
  none.
- Leakage and coverage are 2D measures in reference views. Phone AR, surface quality and
  physical scale were not tested for v2.
- When several models tie on linked photos, the script picks the one with most photos as v1 does.
  On olives, `plate_pre` therefore picked an 8-photo model with 0 points.

## Reproduce

```text
uv sync --locked --group engines
uv run --locked --no-sync python -m scripts.food_mask_compare <jpeg-folder> <new-folder> \
    --method plate-contrast-v1 --reference evaluation/real_food/food-mask-v2/reference-polygons.json
# add --masks-only to score masks without running COLMAP; --repeats 2 to check repeatability
```

## v1 and v2 in the workspace (18 December 2026)

The 14 bread frames were decoded again from the same stream with OpenCV 4.12.0.88. All 14 JPEG
digests matched `decode.json`. They were uploaded to v1 through
`launch_workspace --enable-generation`, then run with v2 using **Run these photos with v2**
(lineage `same_photos`, 4-core Linux container, pycolmap 4.2.1).

| Run | Linked | Distinct viewpoints | Points | Reprojection | Time |
| --- | --- | --- | --- | --- | --- |
| v1 (2 threads, recipe) | 14/14 | 7 | 2,762 | 0.677 px | 19.2 s |
| v2 (1 thread) | 14/14 | 7 | 2,749 before filter, 2,200 food kept | 0.673 px | 26.7 s |

v2 removed 140 plate points and 409 background points (20.0% of the points) after 2.0 s of
masks. Its unfiltered PLY (`7301985a…`) is byte-identical to the single-thread v1 PLY in the
[repeatability check](COLMAP-VERSIONED-V1-WINDOWS.md#repeatability-check-linux-17-december-2026).
So the cameras are the same, and v2 only removes points. The two-thread v1 run is one sample
of a variable outcome. Its 13 extra points are not a v2 effect.

The run page flagged photos 2–8 as taken from the same spot as an earlier photo. This matches
the L15 finding that these frames have no camera motion. Both versions therefore rest on 7
viewpoints. Screenshots are in the private project folder `v2-results/2026-12-18/`.
