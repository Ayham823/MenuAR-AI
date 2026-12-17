# COLMAP sparse reconstruction v1 — Windows browser smoke

Run `22d0af90ceed490d87f9b4c4815386c4` passed the opt-in local Research workflow on
Windows with Python 3.12, PyCOLMAP 4.2.1 and Pillow 13.0.0. Chromium selected
the photos, submitted the versioned recipe, opened the persistent result page
and rendered the packaged point cloud. It checked the original photos and
prepared images, and downloaded the GLB. This used one formerly recorded
public food subject, so it measures end-to-end feasibility.

## Inputs and recipe

- Subject `dish_1550710715`, camera A from [Nutrition5k](https://github.com/google-research-datasets/Nutrition5k),
  Thames et al., CVPR 2021. Data licensed CC BY 4.0. The source stream is
  [camera_A.h264](https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/imagery/side_angles/dish_1550710715/camera_A.h264).
- Source stream SHA-256 `ce0a27c9ed220256c0a5860ec4115682f6cf40597754bbe9e474eccf6fb7ba7a`, matching the archived L14 record.
- OpenCV 4.12.0 decoded frames 24, 28, …, 76 with zero-based indices. The
  uploader received JPEG derivatives encoded at quality 95. The run preserves
  those exact input bytes and a digest of each JPEG passed to the engine.
- Version `colmap-sparse-v1`, same-camera SIMPLE_RADIAL, exhaustive SIFT, CPU
  profile, feature scale limit 1200, SIFT `max_num_features=2048`. The source
  hash of `scripts/engines.py` for this run is
  `550d5d487538eaf8a1a986df4f91a6528bff2bcbf07f829cd775c84fa9a681d4`.

| Field | Observation |
| --- | --- |
| Registered views in selected model | 14 of 14 |
| Sparse points | 2,763 before display trimming, 2,707 in the package |
| Mean reprojection error | 0.67525 px |
| Local processing and packaging | 87.98 s |
| GLB | 520,764 bytes, SHA-256 `a822a495ec65352fa732f39f4bc82ed23146c7d92510b79962c526da99665a29` |
| USDZ | 1,215,296 bytes, SHA-256 `8d8419f7e508d4a636ae932914788725959adedee94b79380646c1ef2ee651a4` |

An earlier oversized request was rejected before creating a run. In separate
trials the Windows PLY header initially prevented packaging after the engine
had reconstructed points, and the local failure receipts were retained. The PLY regression test checks CRLF headers
and an untouched binary vertex payload.

Use the [workspace instructions](../../docs/handoff/MVP_WORKSPACE.md#versioned-reconstruction-on-windows-or-linux)
to repeat the test. This run uses a subset of one camera's sequence. Archived L14
uses multiple cameras and 143 images, so these metrics do not establish a
paired improvement. Plate or rig points may be present. Orientation, food
surface accuracy, physical scale and native phone placement remain unverified.

## Repeatability check (Linux, 17 December 2026)

The 14 prepared inputs from delivery `2026-12-17.1` were rerun on a 4-core
Linux container with pycolmap 4.2.1. Original and prepared input hashes
matched the receipt. Three runs of the v1 recipe (two threads) gave 11, 11 and
14 registered views with 2,141, 2,263 and 2,753 points, in about 28 s each.
The Windows record (14 views, 2,763 points) is therefore one sample of a
variable outcome, not a fixed reference value.

With one thread, five runs gave the same PLY
(`7301985a1a01be927d3b9683e347df87ecbecf8a3b19b8f97f05f91b30d6e996`):
14 registered views, 2,749 points, 0.6735 px mean reprojection error, about
35 s each. Three runs went through the workspace runner with one thread and
two runs used this command:

```text
uv run --locked --no-sync python -m scripts.engines sfm <restored-run>/input <new-folder> --camera-mode SINGLE --cpu-profile --threads 1
```

The single-thread result is repeatable on this Linux host only. Windows has not
been checked. Run v1 and v2 with `--threads 1` on the same host for the paired
comparison, or report the spread over repeated two-thread runs.

## Team recovery

Download the five files from the [private Drive delivery `2026-12-17.1`](https://drive.google.com/drive/folders/15J_2Y5nTdHUt4je7pSsrzui5WaKZWvee).
Use a checkout containing the [delivery pin](../../configs/drive-deliveries.json)
from [PR #231](https://github.com/Ayham823/MenuAR-AI/pull/231). Pass the
downloaded folder or its Drive ZIP to the existing restore command:

```text
uv run --locked python -m scripts.sync_data --delivery 2026-12-17.1 --from <download-path>
```

Keep the three archive parts and the two text files together. The command
verifies all file hashes and the joined archive, restores 36 members to
`<MENUAR_DATA>/restored/2026-12-17.1`, and registers the 3D package for the
next workspace launch. The default data directory is `.local/menuar-data`.
The archive also holds all 14 original JPEGs, all 14 prepared JPEGs, the run
receipt, the engine summary and the selected PLY.

Use the requested delivery version explicitly when you need a prior backup.
Each delivery registers its models independently.

To replay v1, follow the [generation instructions](../../docs/handoff/MVP_WORKSPACE.md#versioned-reconstruction-on-windows-or-linux)
and choose the 14 restored `original` files for a new run. To reopen the exact
historical result with its original/processed photo pairs, initialize a fresh
local workspace first:

```text
uv sync --locked --group engines
uv run --locked --no-sync python -m scripts.launch_workspace --state .local/colmap-v1-review --enable-generation
```

Once the workspace starts, stop it with `Ctrl+C`. Then copy the restored run
and relaunch. The copy command uses the default data directory. Substitute
your `MENUAR_DATA` path if configured.

```text
uv run --locked --no-sync python -c "from pathlib import Path; from shutil import copytree; run = Path('generation/colmap-sparse-v1/22d0af90ceed490d87f9b4c4815386c4'); copytree(Path('.local/menuar-data/restored/2026-12-17.1') / run, Path('.local/colmap-v1-review') / run)"
uv run --locked --no-sync python -m scripts.launch_workspace --state .local/colmap-v1-review --enable-generation
```

From **AI Evolution**, open **COLMAP sparse reconstruction v1** and select
the restored run. The copy operation refuses to overwrite that run. The
registry and the recovered files remain available for later launches.

### Verified restore

On 17 December 2026, all five files were downloaded from Drive into a fresh
Windows directory. `scripts.sync_data` verified the five file pins and the
joined archive SHA-256, extracted 36 members, and registered the GLB/USDZ
package. A separate check verified all 35 digests in `SOURCE-SHA256.txt` and
opened the recovered generation record with its 14 original/prepared pairs
through the same loader the app uses. A fresh local workspace then served
the historical result, all 28 matching image responses and both matching
model downloads. This receipt covers the recovery on the development PC.
The second-device recovery and physical phone AR checks remain open.
