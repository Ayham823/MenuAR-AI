# Engine versions

Each file in `configs/engines` is one engine version that the Playground can run. It pins a commit,
the source files taken from that commit, the command, the result type and the time limit.

## Add a version

1. Commit the engine code and push the branch, so that the commit stays available.
2. Create the file. Repeat `--add-source` for each new Python file:

   ```powershell
   python -m backend.engine_catalog new colmap-surface-v3 --like colmap-surface-v2 --commit HEAD --title "Textured surface v3" --summary "What it does" --limits "What it has not shown"
   ```

3. Edit `command`, `engines` or `packages` in the file if they differ. Describe the pipeline in
   `steps` as `["Name", "What it does"]` pairs; the new file starts without any. Then run
   `python -m backend.engine_catalog check colmap-surface-v3`. It finds missing commits, files and
   imports.

The version then appears in the Playground, AI Evolution, AI Engines and Project Control. Set `selected` to `false` to leave it unticked at first.

## Rules

- The commit, sources, command, result type and preparation of a published version never change.
  `check` compares them with `origin/main`. New code or a new command is a new version. Texts such
  as `summary` and `limits` may be corrected.
- An ID has at most 25 characters, because model names contain it.
- `sparse-points` engines write `summary.json` with `models` and a PLY file. `textured-surface`
  engines write `summary.json` and the finished package.
- A new result type or preparation step needs code in `backend/playground.py`.

Tests: `tests/test_engine_catalog.py`. It holds the original pins of the first five versions and
runs a new authored engine from one file.
