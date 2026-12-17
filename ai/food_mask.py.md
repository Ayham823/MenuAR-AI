# Training-free food and plate masks

`segment(image, method)` returns two full-resolution boolean masks: food, and food plus plate.
CPU only (NumPy, Pillow), deterministic, no learned weights. About 0.2 s per 1600 px photo.

- `plate-contrast-v1` (v2 default): the plate is the largest bright, low-saturation, edge-free
  region near the centre. Food is any pixel inside the plate hull whose CIELAB chroma differs
  from the plate median, or that is much darker than the local plate brightness. Food colour does
  not matter. Pale food on a white plate and non-white plates are untested.
- `hsv-edge-hull-v1`: warm, saturated pixels are food. The plate grows from a ring around the
  food and is closed by a convex hull. It finds no green food.

`parameters(method)` returns the fixed settings recorded in receipts. `label_points` labels each
3D point food, plate or background by the majority of its observed detections. Connected
components use a vectorised union-find. Results: `evaluation/real_food/FOOD-MASK-V2.md`.
