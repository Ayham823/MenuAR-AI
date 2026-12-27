# Food masks v3: separating the food without a white plate

**Result.** `box-cut-v3` is the new default food mask. It has no learned weights. It is good (overlap
of 0.8 or more) on 38 of 60 plate photos and 36 of 36 clip frames. The mask that the engine
`colmap-food-pre-v1` uses, `plate-contrast-v1`, is good on 4 and 7. That published engine does not
change.

**This choice is provisional.** Every scored photo shows a burger from a public dataset. It must be
confirmed on the five dishes photographed for the project.

**These numbers are a second look.** The first settings were set by hand with photos in view that are
licensed for research only. A recorded search then chose new settings on CC BY 4.0 photos alone, and
they were frozen and pushed in `242bc62` before the scoring below. No setting was changed after it.

## Scores

Overlap is intersection over union, from 0 to 1. "Good" is 0.8 or more, "failed" is under 0.5.

| Method | Plates: mean | Good | Failed | Clips: mean | Good | Failed |
| --- | --- | --- | --- | --- | --- | --- |
| `box-cut-v3`, settings from CC BY photos (**in use**) | 0.795 | **38 of 60** | 10 | **0.935** | **36 of 36** | **0** |
| `box-cut-v3`, first settings (no longer used) | 0.806 | 43 | 8 | 0.898 | 32 | 1 |
| `plate-orbit` | 0.553 | 26 | 25 | 0.204 | 3 | 33 |
| `hsv-edge-hull-v1` | 0.506 | 11 | 30 | 0.295 | 0 | 32 |
| `plate-contrast-v1` | 0.197 | 4 | 56 | 0.349 | 7 | 20 |

The new settings are worse on the plates and better on the clips.

| Same photos, `box-cut-v3` | First settings | Settings in use |
| --- | --- | --- |
| Plates, `big` portion (two burgers) | 0.725, 15 of 30 good | 0.729, 13 good |
| Plates, `small` portion | 0.887, 28 of 30 good | 0.860, 25 good |
| Plates, `average` portion | 0.864, 26 of 30 good (used to set them) | 0.870, 26 good (only scored) |
| 11 traced outlines | 0.814, 9 good | 0.781, 6 good |
| 72 linked frames, each photo alone | 0.862, 6 failed | 0.927, 0 failed |
| 72 linked frames, together (`box-cut-session-v3`) | 0.899, 3 failed | 0.936, 0 failed |
| 24 linked frames of the tune clip, alone / together | 0.849 / 0.837 | 0.842 / 0.829 |

Linking the photos of one dish still helps on the three clips kept aside, and still not on the tune
clip. The method takes about 3 to 4 s per photo, against 0.3 to 0.8 s for the others.

## Where it still fails

- **Two separate burgers.** It often keeps one. Eight of the ten failures are photos of the `big`
  portion. There `plate-orbit` has more good masks (18 of 30 against 13), but also more failures
  (10 against 8). The lead over it comes from `small` (25 against 8).
- **Several foods on one plate.** Pizza and sandwich reach only 0.63, although the settings were
  chosen on them.
- **Round white plates seen from above.** `plate-orbit` is better there: 8 of 8 good, against 4.
- **White or grey food on a white or grey plate** is untested.

## References

The three kinds are never mixed.

| Reference | Made by | Photos |
| --- | --- | --- |
| Boxes | People, according to the [dataset page](https://issai.nu.edu.kz/fpb/) | 90 plates |
| Masks | The uCO3D authors' tools (LangSAM and XMem); no human check is stated | 60 frames of 5 clips, and 96 frames for linked photos |
| Outlines | Claude (AI), by eye, before the new method was written. No person has reviewed them | 17, 3 older ones of bread, and 5 of Nutrition5k plates traced before the search |

A box score only tests the outer limits of a mask. My outlines agree with the human boxes (0.93 to
0.98) and with the published masks (0.97 to 0.99).

The 12 outlines over Food Portion Benchmark photos are kept in the private data folder, not here.
They were traced over photos licensed CC BY-NC 4.0, and it is not settled whether that makes them
adapted material, so they are not published. The scores remain. The outlines in
[`outlines-claude.json`](food-mask-v3/outlines-claude.json) are over CC BY 4.0 photos only.

**Masks drawn by a person are still needed.** About 20 would do: four photos of each of the five
dishes. That is the number that would separate the new method from the next best one, given how much
their difference varied in the first look (16 photos by outlines, 20 by boxes).

## Data and split

- [Food Portion Benchmark](https://huggingface.co/datasets/issai/Food_Portion_Benchmark), burgers, 90
  photos, CC BY-NC 4.0: **research and evaluation only, never in the product**.
- [uCO3D](https://github.com/facebookresearch/uco3d), 5 real burgers, CC BY 4.0.
- Nutrition5k, CC BY 4.0: bread (3 frames), steak (2), pizza and sandwich (2), one slice (1).

**Choosing the settings.** [`scripts.food_mask_tune`](../../scripts/food_mask_tune.py.md) used 32
photos, all CC BY 4.0: clips 6-85851-57804 and 16-34616-67955 and the Nutrition5k plates. It refuses
any other licence. Every dish counts the same. The Food Portion Benchmark photos, and the outlines
over them, were only scored. The search is in [`tune-cc-by.json`](food-mask-v3/tune-cc-by.json).

**These photos are too few to settle the numbers.** They show six dishes, two of them burgers. Ten
chosen values lie at the edge of the range that was searched, such as the number of colours and the
width of the edge band, so better ones may lie outside it. The range was not widened after the
scores were seen.

**What is not independent:**

- The steps of the method, and the numbers the search did not cover (box sizes, small limits inside
  the code and the linking of photos), date from the first look, when the `average` photos were in
  view. Those photos no longer choose a setting, but they did influence the design.
- The `average`, `big` and `small` photos share the same scenes and cameras, so the plates never were
  a fully separate test. The clips are.
- The photos kept aside (`big`, `small` and clips 9-26114-747, 12-66401-14400 and 20-94670-95291)
  have now been scored twice. The older methods had been run on them before, and 11 were looked at
  closely to trace outlines.
- In the first look, method and scores arrived in one commit, so its order cannot be checked.

## Tried and dropped

All in the first look, on its tune photos. Numbers are in [`results.json`](food-mask-v3/results.json),
with the first settings. The current scores are in
[`results-cc-by.json`](food-mask-v3/results-cc-by.json).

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
`engine-runs/food-mask-v3/2026-12-25`. The second look is in its `second-look` folder. The shared copy of
this folder leaves out the Food Portion photos with their masks and outlines, so the whole check can be
repeated only on the computer that ran it.

```powershell
python -m scripts.food_mask_tune <folder>/manifest.json FIRST.json
python -m scripts.food_mask_tune <folder>/manifest.json SECOND.json --after FIRST.json
python -m scripts.food_mask_score run <folder>/manifest.json NEW.json --split check --method box-cut-v3
python -m scripts.food_mask_score show NEW.json
```
