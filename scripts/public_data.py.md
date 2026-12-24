# Approved public data

`python -m scripts.public_data` downloads the public files the owner approved, on any computer, and
checks that they are the same bytes.

```text
python -m scripts.public_data list
python -m scripts.public_data fetch uco3d-hamburger
python -m scripts.public_data verify uco3d-hamburger
```

- Files go to `<data>/public/<name>` (see `MENUAR_DATA`), or to the folder given with `--into`.
- `configs/public-data/<name>.json` holds the address, size and SHA-256 of every file, the licence
  and the limits of use. Data is never committed.
- Members of a large ZIP are read with range requests: 0.6 GB instead of the full uCO3D set.
- A running download can be stopped and started again. A local file that differs from the record is
  kept, and the run stops. A file the publisher changed is refused.
- It needs `curl`, which Windows 11 and Linux include.

A new set needs the owner's approval first. Then add its record and a row in
[Rights of the data we use](../docs/05-datasets/DATA-RIGHTS.md). Tests: `tests/test_public_data.py`.
