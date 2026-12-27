# Next-photo benchmark (`next-photo-v1`)

Compares ways to choose the next photo. Every method starts from the same photos, may pick the same
photos and stops at the same number. The first runs are saved but not analysed, so there is no result yet:
[Q49](../NEXT_WORK.md#execution-queue). Rules and methods:
[`ai/view_benchmark.py`](../ai/view_benchmark.py). Recorded scenes:
[`ai/view_scenes.py`](../ai/view_scenes.py). Settings:
[`next-photo-v1.json`](../configs/benchmarks/next-photo-v1.json). Needs the `engines` group.

```text
uv run --locked --no-sync python -m scripts.view_benchmark scanned <HILO_Dataset> <out> --scene scene_00_s0_c1
uv run --locked --no-sync python -m scripts.view_benchmark prepare <clip-folder> <prepared>/<clip>
uv run --locked --no-sync python -m scripts.view_benchmark food <prepared> <out>
uv run --locked --no-sync python -m scripts.view_benchmark report <out> <new.json>
```

Each scene is saved when it is finished, and a stopped run continues with the next one. A clip folder
holds `photos`, `masks` and the COLMAP model of all photos in `sparse`.

| Method | Rule |
| --- | --- |
| `fixed` | Follows a path declared before the run, planned for the exact number of photos |
| `random` | Any allowed photo, three seeds |
| `coverage` | The direction farthest from all directions already photographed |
| `uncertainty` | The photo expected to add most information about the points found so far |

## Add a method

Write `choose(state) -> photo index` and add it to `METHODS`. `state` has the camera position of every
recorded photo, but files and points only from photos already taken. The runner refuses a photo
outside `state.allowed`. Do not change the settings after seeing a result; save a new version instead.
Tests: `tests/test_view_benchmark.py` (no engine) and `tests/test_view_scenes.py`.
