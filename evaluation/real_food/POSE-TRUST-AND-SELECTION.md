# Pose check and repeat-photo selection (24 December 2026)

Level L15 left two open problems: guided matching joined a photo of a **different burger** to a
scene, and half of the bread frames showed one unmoved view. Values:
[`pose-trust-selection-2026-12-24.json`](pose-trust-selection-2026-12-24.json). Code:
[`ai/pose_trust.py`](../../ai/pose_trust.py) and
[`ai/frame_selection.py`](../../ai/frame_selection.py) at `0d5244a`.

## Pose check (`pose-split-half-v1`)

The matches are split into two halves without a common feature track. Each half is mapped alone,
and the cameras are compared (limit 3°). This is repeated for five random splits.

| Set | Photos linked | Confirmed | Weak | Rejected |
| --- | --- | --- | --- | --- |
| Owner burger, 2 scenes, guided SIFT | 7 of 8 | 5 | 1 (`00`) | **1 (`06`, the other burger)** |
| Owner burger, tray only, guided SIFT | 6 of 6 | 5 | 1 (`00`) | 0 |
| Bread, 7 photos, v1 | 7 of 7 | 7 | 0 | 0 |

- The false photo was confirmed by none of 12 splits (7 while developing, 5 fresh ones shown here).
- **One split is not enough.** With 7 bread photos, 3 of 5 development splits doubted good
  photos, because half of 1,513 points is too little to map. The rule "reject only what no split
  confirms" was chosen after seeing this, then tested on the five fresh splits.
- Photo `00` of the tray is probably placed wrongly by a few degrees. There is no reference for it.
- A confirmed tray photo does not mean a usable burger: the points still lie on the tray (L15).

## Repeat-photo selection (`frame-selection-v1`)

Optical flow marks a photo as a repeat when the image moved less than 0.5 % of its width. On the 14
bread photos it removed 7, the ones the model itself places within 0.2° of each other.

| Bread, surface v2 | 14 photos | 7 selected photos |
| --- | --- | --- |
| Linked | 14 of 14 | 7 of 7 |
| Held-out PSNR (`00` / `09` / `13`) | 33.4 / 32.4 / 31.8 dB | 32.1 / 32.4 / 32.3 dB |
| Area covered in those photos | 100 % | 95 to 96 % |
| Holes that had to be filled | 111 | 221 |
| Time (shared PC) | 903 s | 364 s |

Selection saves over half of the time at similar image quality but leaves more holes: repeats
average out noise in the depth maps. It is useful for a fast preview, not as a free gain. The 14
photo score of `00` is flattered by seven near copies of it. Both times were measured while
other jobs ran, so the ratio is approximate.

The 14-photo run also reproduces surface v2 on Windows: 31,900 triangles against 31,897 recorded on
Linux from separately decoded photos.

## Limits

- One known false photo and one good scene. More scenes with known wrong poses are needed before
  the check can block a result automatically.
- If a pattern misleads both halves in the same way, the check agrees with the error.
- The 0.5 % limit was set on this one video.

## Reproduce

```text
uv run --locked --no-sync python -m scripts.matching_sweep --images <prepared photos> --out <new> --config guided
uv run --locked --no-sync python -m ai.pose_trust <new>/guided <prepared photos> <new-check>
uv run --locked --no-sync python -m scripts.surface build <7 selected photos> <new> --version v2
```

Runs, inputs and packages: private project files `pose-trust/2026-12-24/`. The burger photos are
private and stay out of Git.
