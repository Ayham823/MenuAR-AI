# Food masks v3: separating the food without a white plate

**Result.** `box-cut-v3` is the new default food mask. It has no learned weights. On photos that were
not used to set it, it is good (overlap of 0.8 or more) on 43 of 60 plate photos and 32 of 36 clip
frames. The mask that the engine `colmap-food-pre-v1` uses, `plate-contrast-v1`, is
good on 4 and 7. That published engine does not change.

**This choice is provisional.** Every photo here shows a burger from a public dataset. It must be
confirmed on the five dishes photographed for the project.

## Scores on the photos kept aside

Overlap is intersection over union, from 0 to 1. "Good" is 0.8 or more, "failed" is under 0.5.

| Method | Plates: mean | Good | Failed | Clips: mean | Good | Failed |
| --- | --- | --- | --- | --- | --- | --- |
| `box-cut-v3` | **0.806** | **43 of 60** | **8** | **0.898** | **32 of 36** | **1** |
| `plate-orbit` | 0.553 | 26 | 25 | 0.204 | 3 | 33 |
| `hsv-edge-hull-v1` | 0.506 | 11 | 30 | 0.295 | 0 | 32 |
| `plate-contrast-v1` | 0.197 | 4 | 56 | 0.349 | 7 | 20 |

Linked photos of one dish can correct each other (`box-cut-session-v3`). On 72 frames of three
clips this raises the mean from 0.862 to 0.899 and cuts failures from 6 to 3. On the one tune clip
with cameras it did not help (0.837 against 0.849).

The new method takes about 2 to 5 s per photo on a busy PC, against 0.3 to 0.8 s for the others.

## Where it still fails

- **Two separate burgers.** It often keeps one. Seven of the eight failures are photos of the `big`
  portion, which has two burgers. With one burger or less (`small`), 28 of 30 photos are good.
- **White plates seen from above.** `plate-orbit` is better there: 8 of 8 good on round plates,
  against 5 of 8.
- **A yellow ruler** beside the plate was taken for food once and added to it twice.
- **White or grey food on a white or grey plate** is untested.

## References

The three kinds are never mixed.

| Reference | Made by | Photos |
| --- | --- | --- |
| Boxes | People, according to the [dataset page](https://issai.nu.edu.kz/fpb/) | 90 plates |
| Masks | The uCO3D authors' tools (LangSAM and XMem); no human check is stated | 60 frames of 5 clips, and 96 frames for linked photos |
| Outlines | Claude (AI), by eye, before the new method was written. No person has reviewed them | 17, and 3 older ones of bread |

A box score only tests the outer limits of a mask. My outlines agree with the human boxes (0.93 to
0.98) and with the published masks (0.97 to 0.99). On the 11 outlines kept aside the new method has
a mean of 0.814 and a median of 0.947.

**Masks drawn by a person are still needed.** About 20 would do: four photos of each of the five
dishes. That is the number that would separate the new method from the next best one, given how much
their difference varied here (16 photos by outlines, 20 by boxes).

## Data and split

- [Food Portion Benchmark](https://huggingface.co/datasets/issai/Food_Portion_Benchmark), burgers, 90
  photos, CC BY-NC 4.0: **research and evaluation only, never in the product**.
- [uCO3D](https://github.com/facebookresearch/uco3d), 5 real burgers, CC BY 4.0.
- Nutrition5k bread, 3 frames, CC BY 4.0.

The split is by dish and was fixed before the method was written. Tune: the `average` portion, clips
6-85851-57804 and 16-34616-67955, and bread. Kept aside: the `big` and `small` portions and clips
9-26114-747, 12-66401-14400 and 20-94670-95291. The kept-aside photos were scored once with the
new method, after its settings were frozen. The older methods had been run on all of them before, and
17 photos, 11 of them kept aside, were looked at closely to trace the outlines.

## Tried and dropped

All on the tune photos. Numbers are in [`results.json`](food-mask-v3/results.json).

- Cutting with full lightness: shadows look like edges.
- Choosing without looking at colour: it takes the whole tray or plate.
- Trimming the edge before the finer cut: it eats into the food.
- Voting between overlapping candidates: no gain.
- Finding the table plane in the 3D points and keeping what stands on it: 0.847 at best, no gain.

## Ready-made models worth a test

None was downloaded or run. Each needs the owner's approval first.

| Model | Size | Licence |
| --- | --- | --- |
| [SAM 2.1 tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) | about 156 MB | Apache-2.0 |
| [BiRefNet-lite, ONNX](https://huggingface.co/onnx-community/BiRefNet_lite-ONNX) | 224 MB, or 115 MB in half precision | MIT |

SAM 2.1 tiny fits best: it takes a box or a point, and this method already finds one.

## Reproduce

Photos, masks and the photo list are in the private data folder under
`engine-runs/food-mask-v3/2026-12-25`.

```powershell
python -m scripts.food_mask_score run <folder>/manifest.json NEW.json --split check --method box-cut-v3
python -m scripts.food_mask_score show NEW.json
```
