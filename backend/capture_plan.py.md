# Adaptive capture plan (`orbit-gap-plan-v1`)

Reads the camera positions that a finished run saved and says which photos to take next. Nothing
is reconstructed again and no model or weight is used.

| Function | Result |
| --- | --- |
| `viewpoints(model)` | Position, direction and point count of every linked photo, and the table plane, read from the saved sparse model for `run.json` |
| `geometry(receipt)` | Angle around the dish, height above the table and number of different viewpoints |
| `plan(receipt)` | At most 8 shots: `retake`, `fill`, `extend`, `height`, and a stop decision: `continue`, `complete` or `full` |
| `progress(parent, child)` | What the photos added to a session filled, compared with the earlier plan |
| `svg(plan)` | Map seen from above |

Fixed rules: photos every 10°, an open side is wider than 15°, an added photo fills a shot within
5°, one round asks for at most 8 photos, a session holds at most 48. The 10° step comes from the
[bread and olives replays](../evaluation/real_food/ADAPTIVE-CAPTURE.md). A capture is complete when
every photo is linked, no side is open and the photos have more than one height.

On a real burger from uCO3D (level L22) the plan grew 10 photos on one side (92°) to 35 (346°) in four
rounds, with every photo linked. The added photos were the nearest frames of the recorded video.

Limits: it is geometry of camera positions, not of visible food surface. Runs saved before camera
positions were recorded get no plan. Two runs of one session are separate reconstructions, so they
are aligned by the angles of their shared photos; a mean error above 8° is shown as uncertain.

First written for [#240](https://github.com/Ayham823/MenuAR-AI/pull/240). The positions are now read
after the run, so `scripts/engines.py` and the published engine version stay unchanged.
Tests: `tests/test_capture_plan.py`.
