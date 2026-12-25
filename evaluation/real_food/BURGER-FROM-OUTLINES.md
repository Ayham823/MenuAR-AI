# Real burgers from all sides (25 December 2026)

**Question.** Can a real burger become a complete 3D model from a phone video?

**Answer.** Yes for four of five public videos, in shape and colour but without real size. The method
uses the food outlines ([`outline-hull-v1`](../../ai/outline_hull.py.md)). The earlier surface method
fails on the smooth bun. The fifth video did not link.

Data: uCO3D, hamburger class (CC BY 4.0), with its own food masks. Values:
[`burger-outlines-2026-12-25.json`](burger-outlines-2026-12-25.json). Levels L22 and L26.

## Results

120 photos per video. 90 give the model its shape and colour. The other 30, every fourth photo, score it.
The 30 are not fully independent:

- They helped to place the cameras.
- Their masks helped to decide which linked points are food, and those points set the table plane and
  the working area. Without these masks, the median overlap changes by at most 0.1 points and the
  lowest by at most 0.3. The table plane turns by up to 3.4°.
- They come from the same video, so photos close to them built the model.

| Clip | Linked photos | Outline overlap, median (lowest) | Colour, PSNR | Linked points to surface, median |
| --- | --- | --- | --- | --- |
| 6-85851-57804 | 120 | 97.3% (92.1%) | 21.4 dB | 1.7% of the width |
| 9-26114-747 | 120 | 97.3% (94.6%) | 22.8 dB | 1.8% |
| 12-66401-14400 | 120 | 97.0% (95.1%) | 14.0 dB | 1.1% |
| 20-94670-95291 | 120 | 95.6% (93.7%) | 16.2 dB | 1.2% |
| 16-34616-67955 | 23, in the largest of six parts | no model | | |

- **Photos from above matter.** Clips 6 and 9 have none, and their top ends in a point. Clips 12 and
  20 have them, and their top is round.
- **Colour is weak** on clips 12 and 20. One brightness factor per photo does not repair it.
- **Surface v2 on clip 12 (L26):** depth on 33% of the food, about half the burger missing, the model
  tilted.

## Adaptive capture on a real burger

Clip 6 was replayed through the platform. It started with 10 photos on one side. After each run the
nearest recorded frames to the requested angles were added.

| Photos | Linked | Around the burger |
| --- | --- | --- |
| 10 | 10 | 92° |
| 17 | 17 | 165° |
| 24 | 24 | 237° |
| 31 | 31 | 310° |
| 35 | 35 | 346° |

Then only photos at a new height were left to take, and this video has none.

## Limits

No measured shape: an outline overlap does not show hollows, and the hull fills them. The underside is
invented. The masks came with the dataset, so the
platform needs its own food separation (Q34) before this method runs on new photos.
