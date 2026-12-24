# Food on a round plate (`plate-orbit-v1`)

Builds a closed, textured model of food that feature matching cannot link, such as a burger.
The rim of a round, light plate gives each camera's position. The photo order gives the turn
around the dish. The food outlines give the shape and the photos give the colour.

```text
uv run --locked --no-sync python -m scripts.plate_orbit build <photos> <new-folder> --rings 12,12 [--uneven] [--plate-mm 260]
```

**The photos must have:** one round plate that is lighter than the table, its rim visible, the
same zoom and photo size throughout, and at least 6 photos per camera height at roughly equal
turns (`--uneven` corrects handheld turns). `--plate-mm` is the measured plate diameter and is
the only source of real size here.

**It cannot show** hollows that no outline reveals, the underside, or food whose colour matches
the plate. `unseen` scores the model at photos it never used, and `turns` measures the turn
correction. Results: [PLATE-ORBIT-V1](../evaluation/replica/PLATE-ORBIT-V1.md). Tests:
`tests/test_plate_orbit.py`.
