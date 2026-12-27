# `capture/session.py`

Checks one photographed dish before any reconstruction.

- **In:** a folder with original JPEG files, `measurements.json` from the form, and an optional phone
  calibration.
- **Out:** `report.json` (`menuar.capture-check.v1`) and `report.html` in Arabic. Every photo has its
  reasons; missing shots are named by the numbers on the sheet.
- **Needs:** the `engines` group (OpenCV and Pillow). Location data in a photo is noticed, never copied.
- **Run:** `python -m scripts.capture_kit check`, see [the command](../scripts/capture_kit.py.md).
- **Verify:** `python -m unittest tests.test_capture_kit`.

All limits are in `LIMITS` and are copied into each report.
