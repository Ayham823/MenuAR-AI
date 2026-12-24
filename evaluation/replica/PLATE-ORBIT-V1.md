# Burger from plate rim and outlines (`plate-orbit-v1`, 24 December 2026)

**Question.** Can a burger be modelled when no feature matcher links its photos?

**Answer:** yes, on a plastic replica photographed on a turntable. From 24 or 36 photos the engine
builds a closed, textured cheeseburger. Every matcher tried on the same dish failed or gave
wrong cameras. This is not yet shown on real food or on handheld photos.

Values: [`nufood-plate-orbit-v1.json`](nufood-plate-orbit-v1.json). Code:
[`ai/plate_orbit.py`](../../ai/plate_orbit.py) at `0d5244a`.

## Data and method

NU FOOD 360x10 cheeseburger, Nagoya University, CC BY-SA 4.0: three camera heights with 12 photos
each, 30° apart, 720 x 548 px. The dish is a **plastic replica** (`external_replica`).

The rim of the round plate gives each camera's tilt, distance and position. The photo order gives
the turn. Focal length, turning direction and the offset between heights are the values for which
the food outlines agree best (silhouette coherence, Hernandez, Schmitt and Cipolla, 2007). The
shape is the volume that all but one outline allow. Atlas, texture and packages use the surface
v1 code. No feature match, training or weight is involved.

## Results

| Method, same dish | Result |
| --- | --- |
| COLMAP v1, guided SIFT (L16, 24 photos) | 0 photos linked |
| ALIKED + LightGlue (L16, 24 photos) | 24 linked, but only 14 of 23 turns near 30° |
| **plate-orbit-v1, 36 photos** | closed model, 60,000 triangles, GLB and USDZ identical |

**Photos the model never saw.** These photos were left out of calibration, shape and texture. The
comparison is the previous photo of the same ring, shown unchanged.

| Photos used | Ring | Outline overlap (IoU) | Previous photo | PSNR | Previous photo |
| --- | --- | --- | --- | --- | --- |
| 30 | low | 0.946 | 0.919 | 17.1 dB | 13.7 dB |
| 30 | middle | 0.958 | 0.895 | 17.3 dB | 16.8 dB |
| 30 | top | 0.932 | 0.851 | **16.6 dB** | **21.5 dB** |
| 20 (two rings) | low, middle | 0.949 | 0.907 | 17.1 dB | 15.3 dB |
| 10 (one ring) | middle | 0.939 | 0.895 | 18.6 dB | 16.8 dB |

- The outline is better than the previous photo in every case.
- Colour is only moderately accurate. Seen from above it is **worse** than the previous photo: the
  bun looks the same from every side, and the light stays with the camera, so blended photos
  carry the wrong shading.
- 20 % of the texture was seen by no photo (mostly the underside) and is filled from its
  surroundings.

**Uneven turns.** Handheld photos are not exactly 30° apart. Random errors were added to the turns
of 24 photos, then corrected by comparing colours on the common shape:

| Mean error before | After, outlines only | After, colours (used) |
| --- | --- | --- |
| 0° | 3.1° | 0.4° |
| 2.0° / 2.5° | 3.5° / 2.5° | 0.6° / 1.2° |
| 4.0° / 5.1° | 3.1° / 4.1° | 1.0° / 1.2° |

The outline version was the first attempt. It made correct turns worse, because a round bun looks
the same after a small turn, and was dropped.

**Cost.** 24 photos: 54 s, 1.4 GB peak memory, on the owner's PC (12 threads, 16 GB) with other
work running (CPU load 56 to 60 %).

## Limits

- One dish, one rig, one light set-up, black background. The colour limits were chosen on it.
- The reference for turns is the rig's stated 30° step, not a measurement. No reference shape
  exists, so shape accuracy is unknown.
- Hollows that no outline shows stay filled, for example under the bun.
- Size is not real. `--plate-mm` gives real size from a measured plate and is untested on
  measured food.
- A handheld test with a phone on real food is the next step: one burger on a round, plain,
  light plate on a darker table, 12 photos around it at one height and 12 higher.

## Reproduce

```text
uv sync --locked --group engines
uv run --locked --no-sync python -m scripts.plate_orbit build <36 PNG> <new> --rings 12,12,12
uv run --locked --no-sync python -m scripts.plate_orbit unseen <36 PNG> <new> --rings 12,12,12 --skip 4,10,16,22,28,34
uv run --locked --no-sync python -m scripts.plate_orbit turns <photos 1-24> <new> --rings 12,12
```

Inputs, runs and packages: private project files `plate-orbit/2026-12-24/`. Derivatives keep the
CC BY-SA 4.0 licence.
