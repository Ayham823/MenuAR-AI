# Processing engines image

One Docker image for the heavy engines only: **pycolmap 4.2.1** (COLMAP SfM, CPU),
**Blender 4.5.17 LTS** (Cycles CPU, background mode) and **torch 2.15.0+cpu**. The web UI is
unchanged and still runs with `uv` (`python -m scripts.launch_workspace`).

Pins: base image digest, `uv==0.13.0`, `uv.lock` (`engines` group adds pycolmap), and the
official Blender Linux archive SHA-256 `b7d09d1a…0b8d` from
`download.blender.org/release/Blender4.5/blender-4.5.17.sha256`. The build fails on a mismatch.

## Data folder

The container reads the host folder at `/data`: `MENUAR_DATA`, default `.local/menuar-data`
(the same folder `scripts.sync_data` fills: `inbox/`, `restored/`, `registry.json`). Only the nested
`/data/runs` bind is writable for persistent outputs. Use a new directory per run.
Create both directories before invoking Compose. Use ordinary directories without links
and set MENUAR_UID and MENUAR_GID to the host owner on Linux if different from 1000. `sfm` never writes into a non-empty folder.

## Build and run (Windows + Docker Desktop with WSL 2, from the repo in WSL)

```bash
mkdir -p "${MENUAR_DATA:-.local/menuar-data}/runs"
docker compose --profile engines build engines        # ~3 GB image, first build downloads Blender
docker compose run --rm engines check --render        # torch, pycolmap, Blender + 32x32 Cycles frame
docker compose run --rm engines sfm /data/inbox/<photos> /data/runs/<new-name>
docker compose run --rm engines blender --version     # any Blender args, always background (-b)
docker compose run --rm engines versions
```

- `check` prints JSON (`"ok": true`) and exits 1 if any engine fails.
- `sfm` writes `summary.json` (`menuar.engines-sfm.v1`: options, input SHA-256s, per-model
  registered images, points, reprojection error, PLY SHA-256), `model<N>.ply`, `sparse/` and
  `database.db`. Exit 2 means no model was reconstructed.
- Container hardening matches the workspace service: no network, read-only root, all
  capabilities dropped, non-root (`MENUAR_UID`/`MENUAR_GID`, default 1000), memory limit
  `MENUAR_ENGINES_MEM` (default 6g).
- Without access to `download.blender.org`, build only the Python engines:
  `export MENUAR_ENGINES_TARGET=no-blender` in the current shell, then
  `docker compose --profile engines build engines` and
  `docker compose run --rm engines check --skip-blender`. Use `unset MENUAR_ENGINES_TARGET` to return to the full tag.
- `docker compose up` still starts only the workspace service; `engines` is behind a profile.
The `sfm --cpu-profile` option requests two CPU threads for reconstruction,
sets SIFT's `max_num_features` to 2,048, sets the mapper seed and permits small
preview models. The versioned workspace uses this preset with `--camera-mode SINGLE`.
`--threads N` changes the thread count for that preset and is written to the
summary. With two threads, repeated runs on identical inputs can register
different views. Use `--threads 1` for paired comparisons that must repeat
byte-for-byte.

`sfm --mask-dir DIR` ignores what is black in `DIR/<image name>.png` when it looks for features. It
can lose photos: see [food masks v2](../evaluation/real_food/FOOD-MASK-V2.md).
