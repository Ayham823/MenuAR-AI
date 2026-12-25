# Food mask without a white plate (`box-cut-v3`)

CPU only (OpenCV, NumPy), no learned weights, and the same photo always gives the same mask.

| Function | What it does |
| --- | --- |
| `cut` | One photo. Compares many boxes with the ring around them, cuts out each promising box with GrabCut and picks one mask by its edge, its even surroundings, its colour and its place in the photo. Then it cuts the edge again at a higher resolution and trims shadows and plate corners |
| `cut_session` | Linked photos of one dish. Photos that disagree about which 3D points are food correct each other, and the agreed points guide the final edge |
| `model_tracks` | The input of `cut_session`, from a sparse COLMAP model |

`PARAMETERS` holds the settings. [`scripts.food_mask_tune`](../scripts/food_mask_tune.py.md) chose them on
CC BY 4.0 photos only, never on photos for research only.

Limits: it expects one main dish near the middle. Grey or white food on a grey or white plate is
untested. The mask holds the food only and says nothing about the plate. Results:
[`FOOD-MASK-V3.md`](../evaluation/real_food/FOOD-MASK-V3.md). Tests: `tests/test_food_mask.py`.
