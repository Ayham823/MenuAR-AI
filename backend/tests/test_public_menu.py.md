# Public menu integration tests

These tests use temporary SQLite storage and an actual generated mock GLB. They exercise owner isolation, private versus published status, unpublish and missing-file behavior, unknown and revoked owners, the mobile page contract, and deterministic QR destinations under configured and untrusted request origins. The tests also verify the public response exposes only fields needed to display the menu.

From the platform branch run `python -m unittest discover -s backend/tests -p test_public_menu.py -v` using the backend environment. Phone camera scanning and actual WebXR/Scene Viewer/Quick Look sessions require device tests.

The Quick Look test supplies fixture bytes to verify MIME type, GET ranges,
HEAD, and revocation after unpublishing or replacing a job. The end-to-end run
with a real USDZ validates the package separately.
