# `capture/calibration.py`

Calibrates one phone camera and measures a box of known size with it.

- **In:** at least 12 photos of the sheet with the check marker on a box, and the caliper readings.
- **Out:** `menuar.camera-calibration.v1`: the lens, its uncertainty, the measured box, both errors and
  `passed` (at most 1 %).
- **Method:** the lens is fitted on every second photo and the box is measured in the others. The saved
  lens then uses all photos.
- **Needs:** the `engines` group.
- **Run:** `python -m scripts.capture_kit calibrate`, see [the command](../scripts/capture_kit.py.md).
- **Verify:** `python -m unittest tests.test_capture_kit`.

It holds for one phone, lens, zoom and photo size. They are saved as `lens`, and the session check refuses
a calibration that failed or belongs to another lens.
