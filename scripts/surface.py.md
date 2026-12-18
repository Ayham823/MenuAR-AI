# Textured surface for AR (`colmap-surface-v2`, `colmap-surface-v1`)

Turns food photos into a surface with a photo texture that sits on the table in AR. CPU only,
one thread, deterministic. Needs the `engines` group (`uv sync --locked --group engines`).

```text
uv run --locked --no-sync python -m scripts.surface build <photos> <new-folder> \
    --id <model-id> --class real_reconstruction --source "<where the photos come from>" \
    --note "<honest limits>" [--marker-mm 50] [--models <models-folder>] [--version v1]
uv run --locked --no-sync python -m scripts.surface marker marker.png --mm 50
```

`build` writes `summary.json` (input SHA-256s, options, registered photos, depth coverage per
photo, mesh and texture numbers, timings), `depth/` previews, `texture.jpg` and the AR package
`<id>.glb` + `<id>.usdz` + `<id>.json` (`menuar.ar-model.v1`, `representation: textured_mesh`).
Both files hold the same triangles, UVs and texture bytes; the manifest records that check
(`mesh.parity`). With `--models`, the package is copied into a models folder that
`launch_workspace --models` and `scripts.phone_ar` read; existing packages are never overwritten.
`--resume` reuses `work/poses.json` and `work/depths.npz` from an earlier run in the same folder.

`--version v2` (default) adds the realism layer of [`ai/surface_realism.py`](../ai/surface_realism.py):
small holes closed before texturing, side walls only from the outline with their own texture
strip, and an `orm.jpg` map (ambient occlusion in R, roughness in G) that both GLB and USDZ use.
`--version v1` replays `colmap-surface-v1` byte for byte.

## Real size

Print `marker.png` at 100 % and measure the black square. Put it flat next to the plate so it is
visible in at least two photos and pass its side length with `--marker-mm`. The corners are
triangulated (sub-pixel corners) from every photo that sees the marker; the manifest then says `metric` and records
the side spread as uncertainty. Without a marker the package says `display_only` (0.24 m wide).

## What is measured and what is not

The top surface comes from multi-view stereo. Sides that no photo saw are closed straight down
to the table so the food does not look like a floating sheet; the summary counts those triangles
(`unobserved_side_wall_faces`). The plate is not modelled. See
[`ai/surface.py`](../ai/surface.py) for the method and
the evaluations [v1](../evaluation/real_food/SURFACE-V1.md) and
[v2](../evaluation/real_food/SURFACE-V2.md) for results and failures.
