# Food masks for a photo folder

`python -m scripts.food_masks PHOTOS NEW_FOLDER [--model SPARSE_MODEL]` writes `<photo>.png` (white
= food) and `masks.json` with the method, its settings, the photos left without a mask and the
empty masks. `scripts.outline_hull` reads masks named this way. With `--model`, linked photos of the
dish correct each other. Method: [`ai/food_cut.py.md`](../ai/food_cut.py.md).
