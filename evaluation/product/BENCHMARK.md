# Which engine builds real food? (30 December 2026)

**Answer.** `outline-hull-v2`, from about 90 frames of one slow walk around the food. It built four of
five real burgers, and again in a second run. No other engine gave an accepted model of a real burger.
From 12 or 24 frames no engine did.

"Accepted" means that [geometry-check-v3](GEOMETRY-CHECK.md) passed. No food here was measured, so there
is **no accuracy in millimetres**. The settings of the engine and of the check were tuned on burgers 6,
9, 12 and 20. **No independent food has been tested**, so expect worse results on new food.

## Real burgers, 90 frames, `outline-hull-v2`

Five uCO3D clips, CC BY 4.0. "Unseen overlap" compares the model with the uCO3D outlines in 30 frames
that the engine never got: median, and lowest in brackets.

| Burger | Linked | First run | Second run | Triangles | GLB / USDZ MB | Seconds | Peak GB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | 90 | passed, 0.921 (0.863) | passed, 0.936 (0.909) | 30,000 | 1.3 / 2.8 | 436, 324 | 2.2 |
| 9 | 90 | passed, 0.953 (0.934) | passed, 0.949 (0.926) | 30,000 | 1.2 / 2.6 | 293, 348 | 2.1 |
| 12 | 87 | passed, 0.955 (0.854) | passed, 0.956 (0.861) | 30,000 | 1.4 / 2.8 | 320, 313 | 2.1 |
| 20 | 90 | passed, 0.936 (0.851) | passed, 0.935 (0.834) | 30,000 | 1.3 / 2.7 | 409, 285 | 2.1 |
| 16 | 16 | stopped, `insufficient_view_coverage` | not repeated | | | 84 | 0.8 |

Two jobs ran at the same time, so the times are upper values and differ between runs.

## All engines

| Photos | `outline-hull-v1` | `outline-hull-v2` | `colmap-surface-v2` | `plate-orbit-v1` |
| --- | --- | --- | --- | --- |
| Real burgers, 12 frames (5) | 0 accepted | 0 accepted | not run | not run |
| Real burgers, 24 frames (5) | 0 accepted | 0 accepted, 1 unverified | 0 of 2 | does not fit, needs two rounds of 12 |
| Real burgers, 60 frames (4) | not run | 2 accepted, 1 unverified | not run | not run |
| Real burgers, 90 frames (5) | 0 of 2, over 20 minutes | **4 accepted** | not run | not run |
| Rendered burger, 12 photos | `no_food_points` | accepted, overlap 0.953 | tablecloth, refused | not run |
| Rendered burger on a plate, 24 | not run | too few linked | too few linked | accepted, overlap 0.978 |
| Replica burger on a plate, 24 | too few linked | not linked | not linked | accepted, overlap 0.962 |

The replica is a toy and the rendered burgers are drawn, so neither counts as real food.
The overlaps in this table come from the check's own outlines, not from unseen frames.

- Against its known shape, the `outline-hull-v2` model of the rendered burger has a median distance of
  1.8% of its width (90% of points within 3.9%). `plate-orbit-v1` on the plate: 1.6% (4.4%).
- `plate-orbit-v1` took 73 s alone on the computer, and up to 231 s beside other jobs.

## Same cameras for both versions

Cameras from the full video, so only the model step differs. Median unseen overlap:

| Burger | 12 photos, v1 | 12, v2 | 24 photos, v1 | 24, v2 |
| --- | --- | --- | --- | --- |
| 6 | 0.872 | 0.945 | 0.808 | 0.942 |
| 9 | 0.905 | 0.958 | 0.964 | 0.965 |
| 12 | 0.815 | 0.937 | 0.952 | 0.951 |
| 20 | 0.696 | 0.830 | 0.879 | 0.927 |

Version 2 is better in seven of eight. For burger 12 with 24 photos version 1 is level, and its worst
frame is better (0.920 against 0.825).

## What limits the result

- **Linking.** Neighbouring frames up to about 7 degrees apart link, 10 degrees often do not. Burger 16
  fails even with 90 frames.
- **Low photos.** Burger 9 has none under 39 degrees, and its top is too pointed.
- **Table.** About half of a strip of tablecloth is still under burger 20.
- **Outlines only.** Hollows are filled, and the base is estimated.

Nothing new was downloaded for this comparison.

## Repeat it

`python -m evaluation.product.benchmark run <set> <engine>` and `... table` for every figure of every
run. `python -m evaluation.product.real_burgers score <set> <engine>` gives the unseen overlap. The runs
stay in `.local/menuar-data/engine-runs/product-benchmark`; earlier drafts of version 2 end in `-draft`.
