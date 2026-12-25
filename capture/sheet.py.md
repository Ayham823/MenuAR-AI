# `capture/sheet.py`

Measurement sheet `menuar-sheet-v1`: where the 49 markers are, and what photos of them say.

- **In:** grey photos (`detect`, `edge_quality`), then the marker corners of all photos of one camera
  (`solve`). Optional: a known lens, and the measured print size.
- **Out:** the lens, one pose for each photo in sheet millimetres, the shift and turn between two taped
  A4 pages, blur and brightness, and the size and height of the check marker (`check_marker`).
- **Needs:** NumPy. OpenCV (`engines` group) for everything except the layout. Marker detection and
  triangulation come from [`ai/surface.py`](../ai/surface.py).
- **Verify:** `python -m unittest tests.test_capture_kit`.

A marker that is read in the wrong place is dropped. Changing the layout needs a new version name,
because printed sheets stay in use.
