# Food, photo quality, limits and defects for E06

Measurements for the [shared contract](../integration/e06/contract.py). Nothing here rates, ranks or
proposes a view. No learned weights are used: OpenCV (Apache-2.0), NumPy and SciPy (BSD).

| Call | Gives |
| --- | --- |
| `capture_check.observe(jpeg, image_id, food_id, markers=…, pose=…, K=…, dist=…, sheet_required=…, capture_type=…, repeat=…)` | `foodObservation`, `frameQuality`, the mask, and details, for one photo |
| `food_view.solid(photos)` | Length, width, centre and an upper limit of the height on the sheet, from 3 or more placed photos |
| `capture_limits.limits(size, K, food=…, positions=…, operational=…)` | `PhysicalConstraints` |
| `python -m ai.model_evidence <run folder> <engine> <new JSON>` | `ReconstructionEvidence` of a finished build |
| `python -m evaluation.product.capture_report <photos> <new JSON> [reference JSON]` | The first three over a whole session |

**Refused:** `unreadable_photo`, `resolution_too_low`, `too_dark`, `too_bright`, `blurred`,
`duplicate_photo`, `food_cut_off` (not for `capture_type="close_up"`), and `sheet_not_visible` when
`sheet_required` is set. Everything else is a warning.

**Unknown stays null:** food category, visible components, occlusion, visibility, height of one photo,
obstacles, room around the table, nearest focus distance. Without the sheet `clipping` is null,
because the outline is then often only a part of the food.

**Limits of the method.** With the sheet, food is what has a different colour than paper and plate. A
coloured plate counts as food, and white food on a white plate is missed. Sizes rest on the printed
25 mm markers, which nobody has checked with a ruler yet. The height comes from outlines seen from
above and is only an upper limit.

Tests: `tests/test_capture_check.py` (drawn scenes). Results on the recorded pizza photos:
[CAPTURE-CHECK](../evaluation/product/CAPTURE-CHECK.md).
