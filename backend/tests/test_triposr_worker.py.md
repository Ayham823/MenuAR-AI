# TripoSR worker contract tests

Run with `python -m unittest discover -s backend/tests -p test_triposr_worker.py`.
A small stand-in command exercises the real subprocess boundary without torch
or weights in CI. It writes temporary files and uses a valid mock GLB as the
structural fixture. The tests cover artifact promotion and provenance,
timeouts, nonzero exit, malformed output, retry and missing dependencies.
They also check truncated files, external image references and the size cap.
The real CPU inference and HTTP flow are verified separately.

The optional Quick Look tests replace only the export subprocess or simulate
a missing exporter interpreter. They check the package digest, GLB fallback,
and cleanup of any stale package from an incomplete job attempt.
The package success test checks that the measured diameter reaches the exporter
argument list and is recorded in the successful job result.
