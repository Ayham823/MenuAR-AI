# Real size from a printed marker (`real-size-v1`)

`ai.real_size.measure_run(<engine output>, <GLB>, <side in mm>)` reads the printed square (DICT_4X4_50,
ID 0) in the photos of the [camera trace](engine_trace.py.md). It works after any engine that leaves a
trace with real cameras, so no engine version changes. Do not use it with `plate-orbit`, whose cameras
are assumed.

| Field | Meaning |
| --- | --- |
| `status` | `estimated`, or `needs_calibration` with a `reason`. Never `verified`: that needs a second measurement, such as a ruler on the food |
| `display_factor` | Multiply the display model by this to get metres |
| `dimensions_m` | Length, width and height. Length and width are the sides of the smallest rectangle around the model seen from above, however it is turned. The model's base is estimated, so the height is the weakest value |
| `spread` | How far the sides and diagonals of the square disagree. It is not the error of the size |

| Reason | Meaning |
| --- | --- |
| `marker_not_seen_enough` | Read in fewer than 4 photos, or under 20 px wide |
| `marker_seen_from_one_side` | Under 15 degrees between the photos |
| `marker_does_not_fit` | The photos contradict each other, for example because the marker moved |

`resize(<GLB>, <display_factor>, <folder>, <name>)` writes a new GLB and USDZ at real size and returns their
names, hashes and sizes. The original stays, and existing files are never replaced.

**Tested so far (simulation).** A marker was drawn into the 40 traced photos (640 by 360 px) of each of
four real burgers, as if the food were 120 mm wide. The scale came back 0.3% to 0.9% too large with a
50 mm marker and 0.7% to 2.1% with 30 mm. The cameras were taken as exact, so this leaves out their
error, lens errors, bent paper and wrong printing. **No printed marker has been photographed yet.**

Tests: `tests/test_real_size.py`.
