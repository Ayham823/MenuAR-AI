# Result, version and run-comparison pages

`/ai/results/<id>` is the one page of every experiment: a saved ledger record (`L14-...`) or a
private local generation run (`run-<hex>`). Home, AI Studio, AI Evolution, Compare and search
link here; `/ai/3d-ar?model=...` forwards here. A run page shows the original photo, the image
the engine received and the 3D result side by side, its measurements, what its version changes,
runs worth comparing (same photos, or before/after adding photos), downloads and its QR only
while that result is shared. `/ai/generate/<version>` is the version page with the upload form
and its runs; `/ai/compare?a=run-...&b=run-...` compares two runs with deltas and photos.
