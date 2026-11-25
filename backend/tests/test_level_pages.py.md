# AI level navigation and privacy regressions

The test builds entry pages into a temporary directory and exercises the preview through FastAPI. It checks all thirteen level identities, old routes, the three primary links, owner-specific histories and result QR access. A synthetic record tests the Latest selector's digest checks. The fixture exercises routing policy and does not run a reconstruction model.

Run `python -m unittest discover -s backend/tests -p test_level_pages.py -v` in the backend environment.
