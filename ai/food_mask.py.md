# Training-free food and plate masks

`segment(image)` returns two full-resolution boolean masks: food, and food plus plate. It runs on
CPU with NumPy and Pillow only and has no learned weights (`METHOD = hsv-edge-hull-v1`).

- Food: warm, saturated pixels in HSV, opened, small components dropped, closed and hole-filled.
- Plate: bright low-saturation pixels grown from a ring 15–25 px outside the food, stopped at
  image edges, then closed with a convex hull. Plates are assumed convex.

Work happens at a 480 px long edge and is resized back with nearest neighbour. `label_points`
labels each 3D point food, plate or background by the majority of its observed detections.
Tuned on one dish (dark bread on a white plate). Each new food or plate needs its own reference
check before the masks are trusted.
