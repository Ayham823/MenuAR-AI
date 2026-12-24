# Safe record saving

`write_json` replaces a run record in one step and `read_json` reads it. On Windows a file that is
being read cannot be replaced, so a page refresh could stop a running trial. Both functions now
retry for a short time. Tests: `tests/test_backend_foundation.py`.
