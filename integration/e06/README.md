# E06 experimental bridge

Connects the published FA-MONBV PoC-01 release to the product, as an experiment that steers nothing. Off unless `MENUAR_E06=1`. The research folder and its environment are never used: the three planner files are read from Git commit `f8c6b05410a1cb3db8f39acfeaa58057601364d3` (PR 266) and refused when a SHA-256 differs. NBV-15 stays reserved for the final research integration.

Run from the repository root with the product Python environment.

```
$env:MENUAR_E06="1"
.venv/Scripts/python.exe -I -B integration/e06/bridge.py
.venv/Scripts/python.exe -B integration/e06/observer.py
```

Use one terminal for each. The bridge answers `GET /health` and `POST /e06/compare` on 127.0.0.1:5196. The observer opens the product database read-only and writes to `<product root>/e06`.

| File | What it does |
| --- | --- |
| `bridge.py` | MAD, Support, Shape and the PoC-01 manual target for one set of views |
| `contract.py` | the shared contract with units and axes, version 1.0; `contract.schema.json` is made from it |
| `execution.py` | may a decision still be followed: session, release, photos, calibration, age, limits, once only |
| `provider.py` | the client of a research provider, here of the pinned release |
| `track.py` | lens and sheet as they really are, solved from the session's own photos |
| `frames.py` | the only place that converts sheet, display, camera and planner coordinates |
| `poses.py` | camera poses, measured from the printed sheet or read from a finished build |
| `perception.py` | food outline, photo quality and the limits that follow, measured by `ai/capture_check.py`, `ai/food_view.py` and `ai/capture_limits.py` |
| `observer.py` | follows real captures, records what each method would advise, writes the live advice |
| `experiment.py` | controlled replay on real burger photos |
| `replay.py` | repeats a recorded capture photo by photo, marked as an offline replay |
| `dashboard.py` | one JSON file for the comparison page |

## Poses

A pose is `measured`, `reconstructed` or `unknown`. It is never assumed, and without one there is no advice.

- **Measured:** `menuar-sheet-v1` ([capture kit](../../scripts/capture_kit.py.md)) lies under the plate. A flat, well-taped sheet is used as printed. Otherwise `track.py` solves the lens and the real place of each marker from the photos.
- **Estimated:** the same, but the lens is still a typical phone's, photos come from one side only, or some markers were not solved yet. Good enough to guide, not to measure.
- **Reconstructed:** `trace.npz` of a finished build. Its unit is not a length. It comes too late to guide anybody.

Planner frame: degrees, +Z up, azimuth from +X towards +Y, origin at the middle of the sheet or under the model. A growing azimuth is to the right of a person who faces the food.

## Real photos

The owner's two pizza sessions of the night of 30 to 31 December, private and read only. The pages were taped about 3.6 mm and 1 degree off and some markers curl by up to 14 mm, so the flat sheet of version 1 placed 0 of 12 and 17 of 90 photos. Now:

| Session | Placed | Direction against the cameras of the finished build |
| --- | --- | --- |
| 12 guided photos | 12 | 1.4 degrees median, 1.7 at worst |
| 90 walk photos | 81 | 2.1 degrees median, 8.6 at worst |

The others show too few markers. This is agreement between two calculations on the same photos, not accuracy. Photo by photo the answer took 0.7 s and 1.2 s in the median and 5.1 s at worst. Nobody has checked the print with a ruler, so no size is verified.

## What research is told

Each observation holds the pose, lens and sheet, the accepted photos, and the newest food outline, photo quality and distance limits that are ready. They are measured after the answer for a photo is out, so `imageId` may name the photo before. `e06/perception` keeps the numbers, never the outline. From three photos on, `partialGeometry` names an estimated shape: the largest one the outlines allow, not a measured surface. Its points stay in memory. When a build is finished, also a refused one, its measured defects go to the provider and into `e06/feedback`. The published release reads none of this yet: it uses only the directions of the photos, and its answer to feedback is recorded as `release_takes_no_feedback`.

What became of each decision goes back too: shown, photo taken, expired, cancelled. When the person presses "I can't get there", the release gets that view as refused and chooses again; the view stays out until the capture ends.

## Decisions

`<product root>/e06/decisions/<sha256 of the capture ID>.json`, format `menuar.e06-decision.v1`, holds `decision` or the reason in `unavailable`, and the `calibration` for the phone. The server checks it with `execution.py` before showing it and takes one photo for it. A decision lives 120 seconds; the observer asks anew after a photo, a pause or that time. `e06/live` is the older form for the page of version 1.

- **Views:** the release chooses only from a set it is given. It gets the set it was published with, unchanged. Version 1 of this bridge made its own set; that is gone. A view the phone cannot reach goes back to the release with the reason, and it chooses again.
- **Missing in research:** own candidate views for a real scene, limits as input, distance, coverage, gain, budget, stopping, feedback. Their fields are null and nothing takes their place.
- **Strategy:** `support` unless `MENUAR_E06_STRATEGY` or `--strategy` names `mad` or `shape`. The other two are recorded as shadow choices. Anything else gives `strategy_not_published`.
- **Time:** an uneven sheet needs seconds to solve. The answer uses the lens known so far, and the new one is solved after it.
- **Older view choosers:** `ai/next_view.py`, `ai/capture_guidance.py` and `ai/view_trial.py` belong to the earlier stages and are reached only from the spatial study and its scripts, not from the product server. They stay as they are and are not extended.

## Checks

```
.venv/Scripts/python.exe -B integration/e06/check.py
.venv/Scripts/python.exe -B integration/e06/smoke.py
.venv/Scripts/python.exe -B integration/e06/session_test.py
.venv/Scripts/python.exe -B -m unittest tests.test_e06 tests.test_e06_contract
```

`check.py` repeats all decisions of the published PoC-01 run and compares every score, then replays the recorded burger cameras (uCO3D, Meta, CC BY 4.0, https://github.com/facebookresearch/uco3d). `session_test.py` runs the real product server on a throwaway database with drawn photos of known cameras: decision, arrival, one photo for it, and no second one.

## First result: view choice on four real burgers

`experiment.py`, 8 starts per clip, 90 real frames to pick from. Median outline overlap in frames no method may pick, mean of the four clips:

| Method | 4 photos | 6 | 8 | 10 | 12 |
| --- | --- | --- | --- | --- | --- |
| Next frames | 0.485 | 0.533 | 0.542 | 0.587 | 0.632 |
| Even walk | 0.893 | 0.936 | 0.841 | 0.896 | 0.936 |
| Random | 0.784 | 0.879 | 0.808 | 0.873 | 0.922 |
| Fixed order | 0.638 | 0.690 | 0.647 | 0.689 | 0.740 |
| Widest gap | 0.828 | 0.897 | 0.829 | 0.875 | 0.919 |
| MAD | 0.863 | 0.931 | 0.870 | 0.917 | 0.943 |
| Support | 0.855 | 0.928 | 0.870 | 0.916 | 0.946 |
| Shape | 0.851 | 0.927 | 0.870 | 0.915 | 0.945 |

- Support beat the average random choice in 30 to 32 of 32 starts at every number of photos.
- Support and MAD are level. Shape gave nothing over Support.
- An even walk around the dish is about as good: better than Support at 4 and 6 photos, a little worse from 8 on.
- "Next frames" is a weak opponent: neighbouring video frames cover only a small arc.

So the choice of views matters, but these data do not show that Support is better than MAD or than an even walk around the dish. Cameras were known in advance, outlines came with the data set, the grid was coarse and there were only four burgers. Photo linking and the full engine were not tested.

## Limits

- Live tracking on a real phone has not been tested. It ran in desktop Chromium with a drawn camera and real decisions of the release. The pizza photos were placed afterwards.
- The release gets no food outline, so Shape equals Support there.
- Support often asks for a jump of 90 degrees or more. With the sheet that is fine. Without it, photos so far apart do not link.
- Scores belong to one method each and are no confidence values.

## Camera positions without the sheet (checked on 30 December 2026, nothing built)

The sheet does not suit a restaurant, so the phone itself should say where it is.

- **Android:** Chrome offers AR tracking with camera images in the page ([WebXR](https://immersive-web.github.io/raw-camera-access/)), in metres, on phones with ARCore. The size of those images and the accuracy on one dish are unknown.
- **iPhone:** Safari has no WebXR up to iOS 27.3 ([support table](https://caniuse.com/webxr)). ARKit gives the same data to an app.
- **Linking on the computer during the walk:** 90 frames of each of five burger clips, SIFT with at most 2,000 points, about 0.6 s for a photo with four threads. With the first 10 photos linked, the next one was placed in four of five clips, but the fifth after it in only two. The smooth burger 16 was never placed. Errors were compared with the same method on all frames, not with the truth. A jump to a far view, which Support often asks for, mostly loses the position.
- With known cameras `outline-hull-v2` built all four burgers from 12 photos ([benchmark](../../evaluation/product/BENCHMARK.md#same-cameras-for-both-versions)). Without them it accepted none of five.
