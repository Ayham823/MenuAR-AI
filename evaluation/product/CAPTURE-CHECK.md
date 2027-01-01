# Capture checks on the recorded pizza photos (1 January 2027)

One pizza slice, one iPhone, the printed sheet as two taped A4 pages: 12 guided photos and a walk of
90. The photos are private and stay outside Git. The methods were written while looking at these same
photos, so the figures show that they work here and not how well they do on other food.

## Marker reference

`marker_reference.py` triangulates every marker corner with the cameras of the finished build;
`marker_poses.py` compares single-photo poses with them. This is agreement, not accuracy.

| | 12 photos | 90 photos |
| --- | --- | --- |
| Markers in a photo, median (range) | 12.5 (7–48) | 9 (0–19) |
| Photos with 2 or more markers | 12 | 84 |
| Right page against the left one | 3.2, −1.5 and −4.3 mm | 3.6, −2.6 and −4.4 mm |
| Azimuth off with the printed layout, median / 90th percentile | 1.3° / 3.2° | 2.5° / 5.4° |
| The same with the markers where they really lay | 0.2° / 0.6° | 0.4° / 1.5° |

## Food and photo quality

| | 12 photos | 90 photos |
| --- | --- | --- |
| Food outline from the sheet | 12 | 84 |
| Accepted | 9 | 13 |
| Refused: food cut off | 3 | 71 |
| Refused: sheet not visible | 0 | 6 |
| Length × width of the food | 179 × 136 mm | 176 × 136 mm |
| Median camera distance | 289 mm | 241 mm |
| Distance from which the whole slice fits from every side | 294 mm | 283 mm |
| Time a photo, computer partly busy, median | 0.3–0.6 s | 0.2–0.5 s |

The two sessions agree on the size within 3 mm and on the centre within 1 mm. The centre is that of the
smallest circle around the food (`food-view-v2`). Version 1 took the middle of the smallest rectangle,
which jumped by 40 mm on a triangular slice and made the distances about 30 mm too long. Nobody measured the slice or the print with a ruler.
Claude, not a second person, looked at the 16 photos of the walk whose food is closest to the edge: two
of the 71 refusals are wrong (60 and 68, a gap of a few pixels), and one accepted photo touches the edge
(64, with the warning `food_close_to_edge`). The other 68 cut-offs were seen in small pictures only.

Without the sheet the outline comes from `ai.food_cut` and takes up to 4 s. On 100 uCO3D burger photos
with independent masks it overlaps them by 0.89 to 0.96 (median a clip), yet it missed 6 of 10 cut-offs.
That is why `clipping` is null there.

## Defect evidence

| Run | Verdict of the check | Lower quartile of food covered, check's outlines | The same, sheet outlines |
| --- | --- | --- | --- |
| Walk, first build | refused | 0.886 | 0.975 (32 photos) |
| Walk, second build | refused | 0.889 | 0.975 (32 photos) |
| Guided, outline-hull-v1 | passed | 0.982 | 0.964 (12 photos) |

The limit is 0.90. Against the better outlines both refused builds cover the food, so the refusal
probably comes from wrong food outlines inside the check. In 5 walk photos the engine's own outline
missed most of the slice as well. The verdicts and the limit stay as they are; using the sheet outlines
in the check needs a new version of it and the owner's approval. No hole, loose part or non-manifold edge
was found in the three models. 33 to 38 % of their texture was never photographed.
