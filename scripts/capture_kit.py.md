# Capture kit (`menuar-sheet-v1`)

Prints the kit, calibrates a phone and checks a photographed session. Needs the `engines` group
(`uv sync --locked --group engines`), and Edge or Chrome for the PDF files.

```text
uv run --locked --no-sync python -m scripts.capture_kit print <new-folder>
uv run --locked --no-sync python -m scripts.capture_kit calibrate <photos> <new.json> --side 50.0 --height 63.2
uv run --locked --no-sync python -m scripts.capture_kit check <photos> <new-folder> \
    --measurements measurements.json [--calibration phone.json]
```

Photos, filled forms and reports are private. Keep them out of Git.

## The sheet

A3, or two A4 pages taped edge to edge, under a round plate of up to 21 cm. It has 49 ArUco markers
of 25 mm, and the numbers 1 to 12 for the camera positions. Printers scale and tape slips, so:

- four ruler readings on the form give the real print size, for each page and direction;
- the shift and turn between the two pages are computed from the photos;
- without the readings the report says that the size is not verified.

The markers use the dictionary of `scripts.surface`, so `scripts.surface build --marker-mm 25`
also reads real size from the same photos (multiply 25 by the measured print scale). The white
sheet touches a white plate, so `plate-orbit-v1` may not separate the plate on these photos. Use
the poses in `report.json` instead.

## `check`

`report.html` (Arabic) and `report.json` list every photo with its reason when it is not usable:
not the original file, HEIC, too small, another lens, duplicate, blurred, dark, burnt, plate cut
off, sheet not visible or bent. The session passes with 20 usable photos, 10 in each round and no
gap over 45°. Missing positions are named by their printed numbers. The form passes when a second
person took three readings of length, width and height, the food did not sink by more than 3 mm,
and the rights are filled in. The exit code is 0 only when photos and form both pass.

`report.json` also holds the camera and one pose for each photo, in sheet millimetres, for pixels as
stored in the file (EXIF rotation not applied).

The limits are first choices, set on synthetic photos. Review them after the first real session.
The check does not see a plate that moved on the sheet, or focus on the wrong part of the food,
and it says nothing about photo linking or model quality.

## `calibrate`

Glue the check marker to a stiff box, measure the black square and the box height with a caliper,
and take 16 photos around it on the sheet. The lens is fitted on every second photo and the box is
measured in the others. It passes when both errors are at most 1 %.

## Evidence so far

[`tests/test_capture_kit.py`](../tests/test_capture_kit.py) uses synthetic photos with known cameras,
lens distortion, noise and a badly taped join. No printed sheet, real phone or real food has been
used yet, so the 1 % limit is **not yet shown on a real object**.
