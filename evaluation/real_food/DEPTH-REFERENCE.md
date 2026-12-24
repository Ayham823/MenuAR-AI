# Shape check against overhead depth (stopped, 24 December 2026)

**Status: no shape accuracy was measured.** The owner ended development while the first model was
being built. The tool, inputs and partial run are saved so the work can resume. No level is
registered, because there is no result.

## What exists

- [`ai/depth_reference.py`](../../ai/depth_reference.py) (`depth-reference-v1`) moves a model onto an
  overhead depth image with points on the flat sheet beside the plate only, then compares
  heights inside the food. Tested on synthetic shapes only.
- [`scripts/depth_score.py`](../../scripts/depth_score.py) runs it on a `scripts.surface` run. It has
  not been run on a finished model.

## What was checked on Nutrition5k `dish_1557862738` (steak, CC BY 4.0)

| Check | Result |
| --- | --- |
| Printed sheet measured in the depth image | 216.2 x 280.2 mm (US Letter: 215.9 x 279.4 mm) |
| Depth noise on the sheet | 1.4 to 1.5 mm |
| Photos linked, 12 from the full camera arc | 12 of 12, 2,356 points, 0.769 px |
| Fit of the photo model to the sheet | 0.87 mm with 182 of 245 points |
| Food features shared with the overhead photo | 0, so movement of the food between captures is unchecked |

The sheet size assumes a focal length of 616 px (the camera type's nominal value) and Letter paper;
the measured side ratio, 0.772, fits Letter (0.773) and not A4 (0.707).

`frame-selection-v1` was also run, limits unchanged, on 11 videos of 5 dishes. In each it
dropped the still start except for one photo and flagged no gap. There is no reference for the
right selection. The last frame of the steak video is damaged and was left out.

## Resume

Private project files: `nutrition5k/2026-12-24/` (20 original files, 83.4 MB, `SHA256SUMS`) and
`nutrition5k/2026-12-24-shape-check-stopped/` (photo sets, masks, selection, partial run, scripts).

```text
uv run --locked --no-sync python -m scripts.surface build <in/steak-arc> <new-run> --version v2
uv run --locked --no-sync python -m scripts.depth_score <in/steak-arc> <new-run> <realsense_overhead/dish_1557862738> <masks> <new.json> --focal 616
```

Then repeat with `in/steak-recipe`, the earlier fixed choice of 14 photos.
