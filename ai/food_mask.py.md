# Training-free food and plate masks

`segment(image, method)` returns two full-resolution boolean masks: food, and food plus plate.
CPU only, deterministic, no learned weights.

- `box-cut-v3` (default): needs no white plate and returns the food only. See
  [`food_cut.py.md`](food_cut.py.md).
- `plate-contrast-v1` (pinned by the engine `colmap-food-pre-v1`): the plate is the largest
  bright, low-saturation, edge-free region near the centre. Food is any pixel inside the plate hull whose CIELAB chroma differs
  from the plate median, or that is much darker than the local plate brightness. Food colour does
  not matter. Pale food on a white plate and non-white plates are untested.
- `hsv-edge-hull-v1`: warm, saturated pixels are food. The plate grows from a ring around the
  food and is closed by a convex hull. It finds no green food.

`parameters(method)` returns the fixed settings recorded in receipts. `label_points` labels each
3D point food, plate or background by the majority of its observed detections. Connected
components use a vectorised union-find. Results: `evaluation/real_food/FOOD-MASK-V2.md` and
`FOOD-MASK-V3.md`.
