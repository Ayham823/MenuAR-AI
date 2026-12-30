# Camera trace of an engine (`engine_trace`)

`python -m ai.engine_trace <engine module> [arguments]` runs a pinned engine as it is and adds two
files. The product server uses it for every engine that builds on `ai.surface` and
`ai.textured_ar`.

| File | Content |
| --- | --- |
| `<output>/trace.npz` | Up to 40 photos at 640 px or less, their cameras, and the transform from the finished model to those cameras. Read by [`geometry_check`](geometry_check.py.md) |
| `stage.txt` in the working folder | The step that runs now: `align`, `shape`, `texture` or `package`. No engine measures a percentage, so there is none. `outline-hull-v2` says `align` while it links the photos and `shape` from the cutting on |

It changes no value of the engine. For `colmap-surface-v2` the GLB of a traced run is identical, byte
for byte, to the one of the original run. If the engine fails, or the model cannot be placed among its
cameras, there is no trace, and the check answers `unverified`. Tests: `tests/test_engine_trace.py`.
