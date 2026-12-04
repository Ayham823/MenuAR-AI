# Workspace browser fixture

Starts the Stage 07 or Stage 09 disposable loopback preview under the selected locked Python interpreter. Records timing and process memory evidence on stderr. Startup, readiness, browser launch, and shutdown each have independent bounds. Successful setup returns the browser, origin, and an explicit shutdown operation. Setup failures attempt cleanup and preserve both errors. The 15 browser checks exercise the helper through their normal setup and teardown.
