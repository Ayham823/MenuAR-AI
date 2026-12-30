# Geometry check (`geometry-check-v1`)

`python -m ai.geometry_check <run folder> <engine>` decides whether a finished model shows the food
that the photos show, and writes `<run folder>/<engine>/geometry-check.json`. An existing GLB or USDZ
proves nothing. Limits, tested runs and known gaps:
[GEOMETRY-CHECK](../evaluation/product/GEOMETRY-CHECK.md).

| Exit code | Status | Meaning |
| --- | --- | --- |
| 0 | `passed` | None of the known defects was found. This is no accuracy figure, and a person still looks at the model |
| 2 | `failed` | A defect was found. `reason` names the main one, `reasons` all of them |
| 3 | `unverified` | The photos or cameras cannot decide. The model must not be published |

Each entry in `checks` has a status of `passed`, `failed`, `warning` or `unknown`. A passed result
holds no reason and no failed check. The engine needs a [camera trace](engine_trace.py.md).
Tests: `tests/test_geometry_check.py`.
