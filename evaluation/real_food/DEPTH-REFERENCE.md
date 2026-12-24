# Shape accuracy on real food (24 December 2026)

**Question.** How close is a reconstructed shape to real food?

**Answer.** On one real dish (steak), surface v2 is **1.6 mm** off in height (median) over 82 % of the
food, with 12 photos chosen from the full camera path. With the earlier fixed choice of 14 photos
it is **6.1 mm** off. The choice of photos decided the accuracy, and the usual image error did not
show it. This is one dish and one run per photo set.

Values: [`depth-reference-2026-12-24.json`](depth-reference-2026-12-24.json). Code:
[`ai/depth_reference.py`](../../ai/depth_reference.py) and
[`scripts/depth_score.py`](../../scripts/depth_score.py).

## Method

Nutrition5k `dish_1557862738` (CC BY 4.0) has a video from camera A and an overhead depth image. The
dish lies on a printed sheet that both show. The model is moved onto the depth image with sheet
points only, so the food never helps its own score. Heights above the sheet are then compared
pixel by pixel inside the food. The engine and its settings are unchanged surface v2.

**The reference was checked first.** The sheet measures 216.2 x 280.2 mm in the depth image, against
215.9 x 279.4 mm for US Letter. Its noise is 1.4 mm, so errors near that size cannot be told apart.

## Results

| | Selected photos, full path | Earlier fixed choice (`24` to `76`) |
| --- | --- | --- |
| Photos linked | 12 of 12 | 14 of 14 |
| Median height error | **1.57 mm** | **6.08 mm** |
| 90 % of the area is within | 4.95 mm | 17.39 mm |
| A flat slab of the food's median height | 8.71 mm | 8.70 mm |
| Correlation with the real heights | 0.90 | 0.47 |
| Food area covered by the model | 82 % | 87 % |
| Volume above the sheet, covered area only | 138 ml (reference 137) | 119 ml (reference 142) |
| Widest angle between two photos | 27.7° | 12.1° |
| Estimated lens (focal length at 1600 px) | 2,274 px | 3,756 px |
| Image error (reprojection) | 0.77 px | 0.72 px |

- **Why the second model is wrong.** Its photos cover a narrow angle and about half repeat one view.
  COLMAP then misjudged the lens, although it is the same camera, and placed the cameras 30 cm
  away from where the first run has them.
- **The image error is misleading.** The worse model has the lower one. Linked photos and
  reprojection error are not evidence of a right shape.
- Most of the missing area is on steep sides that this one camera did not see.
- The volume agrees only because errors cancel, and it includes the plate under the food.

## The new plate engine on the same dish

`plate-orbit-v1` **failed** ("No ellipse fits the plate rim"). The white plate lies on a white sheet,
so the plate mask covers about 70 % of the photo and its outline is mostly the sheet. The
photos also cover only a part of a circle, with uneven steps. No real-food photos at hand meet its
needs, so it has no success on real food.

## Limits

- One dish, one camera, one run per photo set. The two sets differ in number and spread of photos.
- Size comes from the depth image. The reconstruction alone has no real size.
- The overhead lens value (616 px) is the camera type's nominal value. With 600 or 632 px the
  first model's error is 2.3 or 1.0 mm, and the second's 5.7 or 6.5 mm. The ranking holds.
- No food feature was matched between the video and the overhead photo, so movement between the
  two is unchecked. The height maps line up by eye.
- `dish_1564168739` and `dish_1562099053` have depth but no sheet, so this method cannot score them.

`frame-selection-v1` was also run, limits unchanged, on 11 videos of 5 dishes. In each it dropped the
still start except for one photo. The last frame of the steak video is damaged and was left out.
The 12 photos above are every second selected frame.

## Reproduce

Inputs, masks, runs and models: private project files `nutrition5k/2026-12-24/` and
`nutrition5k/2026-12-24-shape-check/`.

```text
uv run --locked --no-sync python -m scripts.surface build <in/steak-arc> <new-run> --version v2
uv run --locked --no-sync python -m scripts.depth_score <in/steak-arc> <new-run> <realsense_overhead/dish_1557862738> <masks> <new.json> --focal 616
uv run --locked --no-sync python -m scripts.plate_orbit build <in/steak-arc> <new> --rings 12 --step 5 --uneven
```
