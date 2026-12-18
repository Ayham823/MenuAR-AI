# Result, version and run-comparison pages

`/ai/results/<id>` is the one page of every experiment: a saved ledger record (`L14-...`) or a
private local generation run (`run-<hex>`). Home, AI Studio, AI Evolution, Compare and search
link here; `/ai/3d-ar?model=...` forwards here. A run page shows the original photo, the image
the engine received and the 3D result side by side, its measurements, what its version changes,
runs worth comparing (same photos, or before/after adding photos), downloads and its QR only
while that result is shared. `/ai/generate/<version>` is the version page with the upload form
and its runs; `/ai/compare?a=run-...&b=run-...` compares two runs with deltas and photos.

For a version that keeps masks (v2), step 2 and the Compare photo column show
`/ai/generate/<version>/<run>/photo/mask/<n>`: the prepared photo with its saved food and plate
masks drawn on it (food in colour, plate dimmed, background dark). It is drawn on request after
checking the photo and both mask digests against the receipt (409 on a mismatch) and never
stored. When the same photos were run with another version, the run page leads with
"Compare v1 vs v2 on these photos" (baseline on the left). Food-filter measures have plain
labels, and "Distinct viewpoints" (from `backend.capture_coverage`) is a run and compare metric.
