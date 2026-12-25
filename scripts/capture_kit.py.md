# Capture kit (`menuar-sheet-v1`)

Prints the kit, checks a photographed session and calibrates a phone. Needs the `engines` group
(`uv sync --locked --group engines`), and Edge or Chrome for the PDF files.

```text
uv run --locked --no-sync python -m scripts.capture_kit print <new-folder>
uv run --locked --no-sync python -m scripts.capture_kit check <photos> <new-folder> [--calibration phone.json]
uv run --locked --no-sync python -m scripts.capture_kit calibrate <photos> <new.json> --side 50.0 --height 63.2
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

Reads `measurements.json` from the photos folder, or from `--measurements`. `report.html` (Arabic)
and `report.json` list every photo with its reason when it is not usable: not the original file,
HEIC, too small, another lens, duplicate, blurred, dark, burnt, plate cut off or missing, sheet not
visible or not flat.

- **Photos pass** with 20 usable ones, 10 in each round and no gap over 45°.
- **The form passes** when a second person took three readings of length, width and height, the
  plate was measured, the food did not sink by more than 3 mm, and the rights are filled in.

Missing or impossible ruler readings of the print, and lengths that look like centimetres, make the
form incomplete. A calibration is refused when it did not pass, or belongs to another phone, lens,
zoom or photo size.

The exit code is 0 only when both pass. `report.json` also holds the camera and one pose for each
photo, in sheet millimetres, for pixels as stored in the file (EXIF rotation not applied).

## `calibrate`

Glue the check marker to a stiff box, measure the black square and the box height with a caliper,
and take 16 photos around it on the sheet. It passes when both errors are at most 1 %.

## Evidence and limits

Synthetic photos only, with known cameras, lens distortion, noise and a badly taped join
([test](../tests/test_capture_kit.py)). **No printed sheet, real phone or real food has been used
yet**, so nothing here shows accuracy on a real object.

| Check on synthetic data | Result |
| --- | --- |
| 24 dish photos, lens not known | every camera within 1.5 mm at about 500 mm |
| Box of 50 x 63 mm, 12 photos of 12 megapixels | side -0.28 %, height -0.04 % |
| PDF files, marker positions | within 0.12 mm |

- The limits are first choices from synthetic photos. Review them after the first real session.
- The flatness check reports two edges lifted by about 4 mm. One corner lifted by 4 mm passes, and
  moves the computed cameras by about 1.6 mm.
- A page that slips during the session is mostly not detected: a 5 mm slip can stay near the flatness
  limit, and a sheet curled by 1 mm looks like a 3 mm slip. Tape both pages down.
- A height typed in centimetres is not noticed when length, width and plate are in millimetres.
- The check does not see a plate that moved on the sheet, or focus on the wrong part of the food.
- It says nothing about photo linking or model quality.
