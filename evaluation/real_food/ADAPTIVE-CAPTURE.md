# Adaptive capture replay (Q7 development, 18 December 2026)

After a run, the result page now plans the next photos (`backend.capture_plan`): retakes for
unlinked or weak photos, shots inside open sides, shots that continue a one-sided arc, and a
second height. Adding photos to the session (`lineage.kind = "added"`) re-generates, and the new
result page shows what the added photos filled. This file records a replay of that loop on
public real food. Data: [adaptive-capture-2026-12-18.json](adaptive-capture-2026-12-18.json).

## Setup

- **Data.** Nutrition5k side-angle videos (CC BY 4.0, class `public_real_food`), cameras A–D,
  bread dish 1550710715 and olives dish 1551489812, every 4th frame from 52 to 136 (88 frames per
  dish). Video hashes are in the JSON. This is a turntable rig: the plate turns, the cameras and
  the background stay still.
- **Reference.** One COLMAP run per dish on all 88 frames (`scripts.engines sfm`, SINGLE camera,
  4 threads) gives every frame an azimuth and height around the dish: bread 64 frames
  registered, olives 66. It decides which recorded frame a person standing at a planned shot
  would have taken, and it is the yardstick for the true coverage below. It is not used by the
  runs themselves.
- **Loop.** `python -m scripts.adaptive_capture replay` runs the real local generation
  (`colmap-sparse-v2-foodmask`, one engine thread, repeatable) on 8 start photos from camera C,
  reads the plan, takes the nearest recorded frame for each shot (within 5° of azimuth and 12° of
  height, else `not_in_recording`), adds them to the same session and generates again, for up to
  4 rounds. Baseline: the same loop adding as many random unused frames per round (seeds 1–3).
- **Truth.** `true span` is the arc covered by the strongly linked photos in the reference frame.
  `pose error` is how far a run's own azimuths are from the reference after a circular fit.

## Results

One side of the dish (start: 8 camera C frames, about 21–23° of arc; camera C records 73–74°):

| Run | Photos added | Linked | True span | Pose error mean / max |
|---|---|---|---|---|
| Bread, plan | 6 (3 rounds) | 14 / 14 | 23.4° → **74.0°** | 0.8° / 1.4° |
| Bread, random 1 | 7 | 12 / 15, 8 strong | 23.4° → 23.4° | 0.3° / 0.4° |
| Bread, random 2 | 7 | 9 / 15, 8 strong | 23.4° → 23.4° | 0.3° / 0.4° |
| Bread, random 3 | 6 | 12 / 14, 9 strong | 23.4° → 30.7° | 1.2° / 3.1° |
| Olives, plan | 5 (2 rounds) | 13 / 13 | 20.9° → **73.2°** | 0.3° / 0.4° |
| Olives, random 1 | 7 | 12 / 15 | 20.9° → 55.6° | 24.9° / 177.7° |
| Olives, random 2 | 7 | 11 / 15, 8 strong | 20.9° → 20.9° | 0.1° / 0.3° |
| Olives, random 3 | 9 | 15 / 17 | 20.9° → 178.3° | 21.0° / 61.0° |

With the plan, both dishes reach the whole arc that camera C recorded. Every added photo linked,
and the run's own geometry stays within 1.4° of the reference. Random photos from the same
recording mostly do not link (other cameras, wide jumps). When they do widen the span (olives
1 and 3), the run's own model is inconsistent by 21–25° on average. The plan then sees the photos
as weak and asks for retakes. The loop stopped when the next shots were outside the recording:
other heights and the far side are at other cameras' azimuths and are reported, not invented.

**Step size.** The same loop with 15° steps added photos that linked weakly (bread round 1: 3 of
3 weak, no gain until the next round) or at compressed positions (olives: true span 73.2°, the
run's own model 33°, pose error 17.6° mean). With 20° steps, one far bread photo was placed about
40° from where it was taken. The planner therefore uses 10° steps. A session may hold up to 48 photos (a first upload
still takes 4–24). Only the new photos are uploaded.

**Negative: a hole inside the arc.** Starting from camera C frames on both sides of a 44° hole
(12 photos), both dishes reconstruct the two halves about 20° too close together (pose error
mean 20°, max 24–25°). The run then shows one 30–34° arc instead of a hole. The plan asks to
continue the walk rather than fill the hole, and random additions do not repair it either. The
static rig background in this turntable data is a likely cause. Shots that fill holes are covered
by unit tests only. They still need a handheld capture of a still dish.

## Limits

- Turntable recordings, a single camera height per arc, and frames instead of new photos: the
  replay tests the planning and session loop, not how well a person follows the shots.
- Azimuths are in each model's own frame, with "up" from the table plane (RANSAC on the sparse
  points). This is a capture heuristic, not measured surface coverage or 3D accuracy.
- Height shots and the far side could not be taken from these recordings; they need an owner
  capture. Physical AR verification is unchanged.

## Reproduce

```bash
# frames: decode camera_X.h264 every 4th frame 52-136 to <dish>/all4/<X>f<NNN>.jpg (OpenCV)
uv run --locked --no-sync python -m scripts.engines sfm <dish>/all4 <dish>/ref --camera-mode SINGLE --cpu-profile --threads 4
uv run --locked --no-sync python -m scripts.adaptive_capture replay <dish>/all4 <dish>/ref/summary.json <new-folder> \
  --start Cf052,Cf056,Cf060,Cf064,Cf068,Cf072,Cf076,Cf080 --rounds 4 [--baseline random --seed N]
```
