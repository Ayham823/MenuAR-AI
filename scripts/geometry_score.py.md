# Model measurement (`geometry-score-v1`)

One command measures a 3D model's accuracy, completeness, dimensions, volume and processing time.
Method: [`ai/geometry_score.py`](../ai/geometry_score.py). Needs the `engines` group. Results and
limits: [GEOMETRY-SCORE](../evaluation/real_food/GEOMETRY-SCORE.md).

```text
uv run --locked --no-sync python -m scripts.geometry_score depth <reference> <masks> <new.json> --focal 616 --run <photos> <run-folder>
uv run --locked --no-sync python -m scripts.geometry_score mesh <model> <reference> <new.json> --up y
uv run --locked --no-sync python -m scripts.geometry_score check <new.json> [--model <model>]
```

| Command | Reference | Use |
| --- | --- | --- |
| `depth` | Overhead depth image with `sheet.png` and `food.png` masks | Real food on a printed sheet |
| `mesh` | A known mesh in the same position | Scanned or authored objects |
| `check` | The model itself | Puts five known errors in and fails if one is not reported |

## What the numbers mean

- **Accuracy:** how far the model is from the reference. `mesh` uses the distance to the nearest
  surface, `depth` the height difference at each food pixel. Do not compare the two directly.
- **Completeness:** how much of the reference the model has within 1, 2 and 5 mm. Missing parts
  count as failures.
- **Dimensions:** smallest box standing on the table. With `depth`, only the height is a result,
  because the food mask limits length and width.
- **Volume:** `mesh` gives the exact volume of a closed model. Open edges are continued straight down
  to the table (`closed: false`). `depth` gives the volume above the sheet, plate included.
- **Processing time:** the steps saved in the run's `summary.json`. A repeated run reuses saved steps
  and gets a warning; pass the first run's file with `--summary`.

## Rules

- `mesh` never moves or resizes the model by itself, because that would hide errors. Give a known
  position with `--move` (4x4 matrix in metres) and units with `--model-unit` and `--reference-unit`.
- Models are `.obj`, `.npz` (`verts`, `faces`) or a `.glb` written by this project. A `display_only`
  GLB has no real size, so its millimetres mean nothing.
- `depth --aligned <score.npz>` scores a result of `scripts.depth_score` again in seconds.
  `--lift-mm 5` puts in a known height error.
- `depth --run` works on a temporary copy; the run folder is not changed. No command overwrites a file.

Tests: `tests/test_geometry_score.py`.
