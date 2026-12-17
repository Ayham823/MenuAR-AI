# Food masks v2 against COLMAP v1 on the 14 bread photos

**Question.** Where does removing the plate and background help, without losing linked photos or
food detail? **Answer on this dish:** both placements remove about 87% of the non-food
detections and keep all 14 photos linked. Filtering after reconstruction keeps more of the food
and leaves the v1 camera poses untouched, so it is the runnable v2 recipe. Masking before
matching is about 10 s faster and was the only setting that linked all 14 photos in every
two-thread repeat. One dish only. Repeat on a different real dish before generalising.

## Inputs

- Nutrition5k `dish_1550710715`, camera A ([dataset](https://github.com/google-research-datasets/Nutrition5k),
  Thames et al., CVPR 2021, CC BY 4.0). Stream SHA-256 `ce0a27c9…7ba7a`, the same as v1 and L14.
- Frames 24, 28, …, 76 decoded with OpenCV 4.12.0 (`opencv-python-headless==4.12.0.88`) on Linux
  and written as JPEG quality 95. Frame `00.jpg` SHA-256 `49b7a265…d568ca`; all 14 digests are in
  [`comparison.json`](food-mask-v2/comparison.json) under `sources`. The Windows decode in
  delivery `2026-12-17.1` was not downloaded here, so byte identity with it is not established.
  The v1 result below (14/14, 2,749 points) matches the single-thread v1 run reported in the
  review of [PR #231](https://github.com/Ayham823/MenuAR-AI/pull/231).
- Same preparation as v1 (`backend.level_generation.prepare`, 1600 px, quality 92).

## Method

Engine for every configuration: PyCOLMAP 4.2.1, SIMPLE_RADIAL, one shared camera, exhaustive SIFT
with 2,048 features, mapper seed 42, **one thread**. With two threads the same v1 input gave 14,
11 and 10 linked photos in three repeats. With one thread, both repeats of every configuration
produced byte-identical PLYs.

Masks are from [`ai/food_mask.py`](../../ai/food_mask.py) (`hsv-edge-hull-v1`). They use colour
rules, edges and a convex plate hull, with no training or weights. Masks for all 14 photos took
20.3 s on a 4-core cloud CPU.

| Config | What changes |
| --- | --- |
| `v1` | Full photos (baseline). |
| `food_pre` | COLMAP feature masks: food only, before matching. |
| `plate_pre` | COLMAP feature masks: food + plate, before matching. |
| `food_post` | v1 reconstruction, then points whose detections fall mostly on food are kept. |
| `plate_post` | v1 reconstruction, then points mostly on food or plate are kept. |

Reference masks are coarse polygons for views 00, 10 and 13, traced by eye, independently of the
colour rules ([`reference-polygons.json`](food-mask-v2/reference-polygons.json)). **They were
traced by Claude, not by a person, and are pending owner review.** The automatic masks scored
food IoU 0.906–0.925 (recall 0.948–0.962) and food + plate IoU 0.929–0.963 against them.

Leakage and coverage use the detections tracked in the three reference views. *Non-food* means
off the reference food polygon. *Off-plate* means off both polygons. *Coverage* is the share of
32 px food cells containing at least one tracked detection.

## Results

| Config | Linked photos | Points | Reproj. px | Non-food detections | Off-plate | Food coverage | Time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v1 | 14/14 | 2,749 | 0.673 | 23.8% | 14.9% | 0.891 | 35–38 |
| food_pre | 14/14 | 2,088 | 0.677 | **3.1%** | 0% | 0.876 | 48–49 |
| plate_pre | 14/14 | 2,113 | 0.692 | 8.2% | 0% | 0.876 | 53 |
| **food_post (v2)** | 14/14 | 2,131 | 0.673 | **3.1%** | 0% | **0.881** | 56–58 |
| plate_post | 14/14 | 2,340 | 0.673 | 8.8% | 0% | 0.891 | 56–58 |

Time is the range across the two repeats. It covers masks for all photos (20.3 s), the engine,
and the post filter (0.2 s). The engine alone took 35–38 s for v1, 28–29 s for food_pre and 33 s
for plate_pre.

- **Background.** v1 puts points on the printed calibration markers and the table edge. All four
  mask settings remove every off-plate detection in the reference views.
- **Food detail.** Post filtering keeps all 2,131 points that v1 placed on food and loses 1.0
  point of food coverage. Pre masking rebuilds with fewer food points (2,088) and loses 1.5
  points of coverage.
- **Registration.** No setting lost a photo with one thread. In the earlier two-thread trial,
  v1 linked 14, 11 and 10 photos, while food_pre linked 14 in all three repeats.
- **Food + Plate** keeps a visible plate rim (209 plate points after post filtering), which may
  help as a scale or placement cue later. For bread alone it adds about 6 points of leakage.

Contact sheets show the input, both masks and each configuration's labelled detections for views
00, 10 and 13. The packaged GLB/USDZ for all five configurations, every mask, the per-view
figures and the full `comparison.json` are in the private project files under
`food-mask-v2/2026-12-17/`. They are not committed because they are derived frames.

## Runnable v2

`colmap-sparse-v2-foodmask` in [`backend/level_generation.py`](../../backend/level_generation.py)
and [`frontend/versions.py`](../../frontend/versions.py) is the `food_post` recipe. Running it on
the same 14 JPEGs through `Generation` produced the same v1 engine PLY (`7301985a…`), 2,749 points
before the filter and 2,131 after. Each receipt stores both masks per photo and the filter counts.

## Limitations

- One dish and one camera. The colour rules are tuned to dark bread on a white plate, so pale or
  white food on a white plate will fail. Test a different real dish before generalising.
- The reference masks are three coarse AI-traced polygons, not human ground truth.
- Leakage and coverage are 2D measures in three views. Phone AR, surface quality and physical
  scale were not tested for v2.
- Masking is pure-Python connected components and takes about 1.4 s per photo. That cost
  dominates the v2 time difference.

## Reproduce

```text
uv sync --locked --group engines
uv run --locked --no-sync python -m scripts.food_mask_compare <folder-with-the-14-jpegs> <new-folder> \
    --reference evaluation/real_food/food-mask-v2/reference-polygons.json --repeats 2
```
