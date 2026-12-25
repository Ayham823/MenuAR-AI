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
| `check` | The model itself | Puts five known errors in, one at a time, and fails if the numbers miss one |

## What the numbers mean

- **Accuracy:** how far the model is from the reference. `mesh` uses the distance to the nearest
  surface, `depth` the height difference at each food pixel. Do not compare the two directly.
- **Completeness:** how much of the reference the model has within 1, 2 and 5 mm. Missing parts
  count as failures.
- **Dimensions:** the smallest box standing on the table. One stray point changes it. With `depth`,
  only the height is a result (98th percentile above the sheet), because the food mask limits length
  and width.
- **Volume:** `mesh` gives the exact volume of a closed model. Open edges are continued straight down
  to the table (`closed: false`), so a hole in the top counts as empty. A separate piece that is
  subtracted (a hollow space or inverted faces) gives a warning. `depth` gives the volume above the
  sheet, plate included, for the covered part only.
- **Processing time:** the steps saved in the run's `summary.json`. A repeated run reuses saved steps
  and gets a warning; pass the first run's file with `--summary`.

## Rules

- `mesh` never moves or resizes the model by itself, because that would hide errors. Give a known
  position with `--move` (JSON 4x4 matrix in metres; it may include scale) and units with
  `--model-unit` and `--reference-unit`. With known camera positions,
  `ai.depth_reference.similarity` gives the scale, turn and shift for that matrix.
- Remove the table and other objects from a model first. Everything in the file is scored.
- Models are `.obj`, `.npz` (`verts`, `faces`) or a `.glb` written by this project. A GLB whose
  manifest says `display_only` gets a warning, because its size is not real.
- `depth --run` works on a temporary copy of the run and saves the placed model as `<new>.npz`.
  `--aligned <new>.npz` scores it again in seconds. `--lift-mm 5` puts in a known height error.
- No command overwrites a file.

From Python: `score_mesh((verts, faces), (reference_verts, reference_faces), up=(0, 0, 1))`, in metres.

Tests: `tests/test_geometry_score.py`.
