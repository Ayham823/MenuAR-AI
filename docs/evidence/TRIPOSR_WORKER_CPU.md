# Local CPU inference through the MenuAR worker

This development run used the official TripoSR hamburger example and the
pretrained upstream checkpoint on the WSL machine. The input was composited
onto RGB gray `(128, 128, 128)` before making the normal multipart upload.
The app saved its canonical RGB PNG and queued the job in an isolated SQLite
database. The worker launched the pinned CPU runner from the existing research
runtime. See [reproduction commands](../../backend/README.md#run-with-triposr-on-cpu)
and the [official input and source](https://github.com/VAST-AI-Research/TripoSR/tree/107cefdc244c39106fa830359024f6a2f1c78871).

| Field | Observed value |
|---|---|
| Research runtime commit | `13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f` |
| Upstream source commit | `107cefdc244c39106fa830359024f6a2f1c78871` |
| CPU environment | Ubuntu WSL, PyTorch `2.15.0+cpu`, four threads |
| Marching-cubes resolution | 48 |
| Checkpoint SHA-256 | `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee` |
| Canonical input SHA-256 | `4edd3e29a3d4fa213b7403d5ccaca3026b6a063aa6ad88d9281836243ba63362` |
| Output GLB SHA-256 | `6eafd36187c9a3006bf533470318aa1a3765fce603507d1d665f8b09302c1d75` |
| GLB size | 64,384 bytes |
| Geometry | 1,583 vertices, 3,174 triangles with vertex colors |
| Measured runner time | 58.15 s from before model load through mesh export, after Python/torch startup |
| Peak runner RSS | 1,912.7 MiB |

The separate worker recorded `triposr` and advanced the dish to review. A
premature publish request returned HTTP 409 and the customer page returned 404.
After approval and publication, the public menu listed the dish and the served
GLB matched the private preview bytes and contained `COLOR_0`. The desktop
customer viewer rendered the model and displayed its TripoSR label. Unpublishing
revoked the customer page and model routes. The rendered sample had coarse
geometry and visible gray surfaces. This run establishes integration on one
upstream fixture. Quality on restaurant photos, texture baking, phone AR and
independent review remain open.

The [Khronos glTF Validator](https://github.com/KhronosGroup/glTF-Validator)
`2.0.0-dev.3.10` reported zero errors, warnings and info messages on the served
file. It reported three `BUFFER_VIEW_TARGET_MISSING` hints for position, color
and index views. The result uses vertex colors and has no baked textures.
