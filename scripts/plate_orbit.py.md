# `scripts/plate_orbit.py`

Builds a food model from photos taken around a round plate, with the engine in
[`ai/plate_orbit.py`](../ai/plate_orbit.py.md). Photos are read in name order.

```text
uv run --locked --no-sync python -m scripts.plate_orbit build <photos> <new> --rings 12,12
uv run --locked --no-sync python -m scripts.plate_orbit unseen <photos> <new> --rings 12,12 --skip 4,10
uv run --locked --no-sync python -m scripts.plate_orbit turns <photos> <new> --rings 12,12
```

- `build` writes the model package. `--rings` gives the number of photos at each height,
  `--uneven` corrects unequal turns, and `--plate-mm` gives real size from a measured plate.
- `unseen` leaves photos out of the whole build and scores the model on them.
- `turns` adds known turn errors and reports how well they are recovered.

The output folder must be new. Results and limits:
[PLATE-ORBIT-V1](../evaluation/replica/PLATE-ORBIT-V1.md).
