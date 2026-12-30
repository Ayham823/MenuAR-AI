# When does a model count as food? (`geometry-check-v1`, 30 December 2026)

**Question.** An engine once returned 21,816 triangles of tablecloth around an empty middle, and the
product called it a success. Can the product notice this by itself?

**Answer.** Yes, for this case and the others below. The check refuses that very run as
`background_only`. It also refuses a stretched burger that fitted every photo, because all photos came
from one side. It has one known gap: with a round food it cannot notice cameras that are turned
wrongly.

## How it works

1. The engine's [trace](../../ai/engine_trace.py.md) gives up to 40 photos with their cameras.
2. The check cuts the food out of 12 of them by itself. Outlines that contradict the others are
   dropped, one at a time, while half of the photos stay. A second cutter, for coloured food on a
   light plate, takes over if its 12 outlines fit together better than those of the first.
3. All remaining outlines together allow a coarse volume. The model must fill it and stay inside it.

| Check | Limit | If it fails |
| --- | --- | --- |
| Triangles, broken or flat faces | At least 200 triangles, at most 20% degenerate | `invalid_mesh` |
| Linked photos | At least 4 and half of all photos | `insufficient_camera_registration` |
| Reprojection error | At most 3 px | `insufficient_camera_registration` |
| Widest gap between cameras around the food | At most 120° | `insufficient_view_coverage` |
| Food covered in the photos and on the coarse surface | At least 15% of both | `no_food_geometry`, and `background_only` if 80% of the model lies outside the food |
| The same, for a complete model | At least 75% and 60% | `insufficient_food_coverage` |
| Model outside the food | At most 45% | `excessive_background` |
| Overlap of model and food outline | At least 50%, warning under 80% | `inconsistent_silhouettes` |
| Loose parts, colour difference, invented side walls | Warning only | |

**Unverified, not refused:** the outlines contradict each other (`food_masks_unavailable`), the photos
are only weakly linked (`cameras_weakly_linked`), the engine left no trace (`cameras_unavailable`), or
the check itself broke (`check_error`). The product must not publish such a model.

## Tested on

The limits were chosen on these runs, so the runs do not prove how the check does on new food.

| Run | What it is | Result |
| --- | --- | --- |
| Known failure, `colmap-surface-v2` | Rendered smooth burger, 12 photos. The model is tablecloth | `failed`, `background_only`. Food covered 1.5%, outside the food 97% |
| `outline-hull-v2`, same 12 photos | Complete burger | `passed`. Outline overlap 96% |
| `plate-orbit-v1`, 24 photos | Complete replica burger on a plate | `passed`. Overlap 96% |
| `plate-orbit-v1`, 24 rendered photos | Complete burger on a plate, median error 1.6% of its width against the known shape | `passed`. Overlap 98% |
| `outline-hull-v1`, real burger 6, 24 photos | 5 photos linked | `failed`, `insufficient_camera_registration` |
| `outline-hull-v2`, real burger 9, 24 photos | 12 photos linked, all from one side. The burger is twice as long as it should be | `failed`, `insufficient_view_coverage`. Every other check passes, with 92% overlap |

Mistakes that were found and corrected on the way:

- Both good `plate-orbit` models were refused, because the first cutter keeps the whole plate in some
  photos and only the bun in others. Hence the second cutter, and the search for contradicting
  outlines.
- The stretched burger passed, until the gap between the cameras was measured.

## Known gaps

- **Wrongly turned cameras.** Real burger 6 was linked again with lower limits. One result held 20
  photos, some of them turned by about 40° against the linking of the full video. The outlines of the
  round bun still fitted, and all checks passed. So a model from weakly linked photos never passes.
- **Hollows.** An outline shows none, so a bite or a bowl can be filled without notice.
- **The food cutter.** The check and the outline engines use the same cutter (warning
  `silhouettes_not_independent`). If it is wrong in the same way in all photos, both are wrong.
- **Several dishes in one photo** are not told apart.
- It gives no accuracy in millimetres. That needs a measured food.
