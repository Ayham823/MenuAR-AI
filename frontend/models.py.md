# Saved 3D models

Lists packages made by `python -m scripts.phone_ar import-ply` (or `build-authored`) after checking every file against its manifest hash, and reads their saved points for the browser viewer. Attach a folder with `python -m scripts.launch_workspace --models <folder>`; `<state>/ar-models` is used when it exists. Nothing is recomputed: the viewer gets the packaged positions and colours, evenly thinned to at most 12,000 points with the shown and total counts.

See the [workspace runbook](README.md) for verification commands.

The optional local bread-comparison directory contains comparison.json with ordered models (package ID to GLB and USDZ digests) and photos (14 original SHA-256 records). Each request checks the selected JPEG against its recorded hash.
