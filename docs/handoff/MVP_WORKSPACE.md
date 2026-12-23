# MenuAR AI local development and review candidate

Use a separate checkout and a separate local store on each computer. [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) records the current baseline and approved operations.

## Launch

On x86-64 Windows or Ubuntu with Git, Python 3.12 and uv 0.13.0, run:

```text
uv run --locked python -m scripts.launch_workspace
```

Open Research & AI at `http://127.0.0.1:8765/ai/studio` or Control Center at `http://127.0.0.1:8765/control`. The command initializes `.local/menuar-workspace` and preserves the two scopes on restart. Use `--state` for a separate empty directory. Use the existing owner-scoped workflow for approved study stores. The launcher creates local reader access and does not grant operator, restaurant, or Locked Test rights.

On Windows, run `.\start.ps1` for native development. Use
`.\start.ps1 -Offline` after the locked dependencies and pinned Git
revisions are prepared.

For the isolated workspace on Windows with Docker Desktop, prepare or rebuild
the local image once, then run offline:

```powershell
.\start.ps1 -Docker -Prepare
.\start.ps1 -Docker -Offline
```

Use the URL printed by the launcher. Open
[AI Playground](http://127.0.0.1:8765/ai/playground/runs) to browse saved
trials, input images and downloadable 3D results in Docker. The native
launcher provides the existing controls for generation and QR sharing.
On Ubuntu, use `python -m scripts.container_bridge --start` for initial
Docker setup and `--offline` for subsequent launches.

The image runs as a non-root user in an isolated network namespace with a read-only base and a dedicated data volume. The local bridge forwards the browser connection without opening a container network port or replacing origin checks. To stop the container while preserving its volume, run `docker compose down`. The container supports the browser screening workspace. Use the native locked checkout for workflows that pin Git provenance. Review external authentication, HTTPS, separate custody, storage, and operating approvals before any public deployment. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) · [uv in containers](https://docs.astral.sh/uv/guides/integration/docker/)

## Load saved 3D results on Windows and Docker

Download the pinned Drive delivery, then run this from the checkout:

```text
uv run --locked python -m scripts.sync_data --delivery 2026-12-16.1 --from PATH_TO_DOWNLOAD
uv run --locked python -m scripts.sync_data --status
```

Restart the native launcher or rebuild the Compose workspace after syncing.
Open `http://127.0.0.1:8765/ai/ar` and select L05 or L14. The launcher loads
verified packages from the delivery registry. To check a separate directory
of packages, start the native launcher with `--models PATH_TO_MODELS`.

The Compose workspace mounts the same `MENUAR_DATA` directory read-only at
`/deliveries`. Its writable workspace database remains in the `workspace-data`
volume. Set `MENUAR_DATA` in the shell before running both the sync and Compose
commands if you use a directory other than `.local/menuar-data`. The Compose
viewer does not need the optional `engines` service to open saved results.

## Capture and review

### Versioned reconstruction on Windows or Linux

On an authorized local workspace use `uv sync --locked --group engines`, then
`uv run --locked --no-sync python -m scripts.launch_workspace --enable-generation`.
In **AI Evolution** open **COLMAP sparse reconstruction v1**. Use 4–24 distinct
overlapping JPEGs taken with one camera. The preview preserves original bytes,
the oriented JPEGs actually sent to the engine, configuration and the output
or failure status under `<state>/generation/colmap-sparse-v1`. From the same
version page reopen any run or start a new one. The historic multi-camera L14
benchmark is maintained as a separate evidence record.

Saved points use display scale. Review them for background contamination before
drawing quality conclusions. The runnable recipe is separate from phone-sharing
catalog entries and is enabled explicitly for the local Research workspace.

AI Studio screens two JPEGs, then compares additional views and saves summaries locally. Open a saved summary with its separately supplied SHA-256. Importing the summary displays aggregate observations without rerunning matching, transferring a database or producing a dataset pin. Exported summaries still follow the project transfer policy. The [CR-017 exchange](../00-project/cr-017/EXCHANGE.md) governs approved synthetic artifacts.

The calibrated study displays original photos, sparse revisions, estimated cameras, reprojection, and registration-first next-view guidance. Count caps and diminishing sparse support pause capture for review. A calibrated final surface, physical scale, and a trained FA-MONBV decision are separate evidence.

## Compare CPU matchers

Use a private output directory and the existing authorized input paths. Install the optional hashes into a separate directory and expose that directory only for the comparison process:

```powershell
uv pip install --only-binary :all: --require-hashes --no-deps --target .local/capture-extra -r requirements/capture-comparison.txt
$env:PYTHONPATH = (Resolve-Path .local/capture-extra).Path
uv run --locked python -m scripts.compare_capture first.jpg second.jpg --out .local/pair-results.json
```

In Bash replace the assignment with `export PYTHONPATH="$(pwd)/.local/capture-extra"`. Each output is new and includes input hashes, matcher versions, support on a deterministic check subset, and the homography diagnostic. `--roi` accepts two manually specified normalized rectangles for a separate sensitivity check. No model weights or calibration values are downloaded. [OpenCV wheel](https://pypi.org/project/opencv-python-headless/5.1.0.95/) · [NumPy wheel](https://pypi.org/project/numpy/2.5.5/)

MVP v1.0 release acceptance still requires an independently qualified real-food reconstruction, interactive additional-view registration with measurable updates, and a review on a second authorized physical computer. Do not create a release from an engineering candidate that lacks this evidence.
