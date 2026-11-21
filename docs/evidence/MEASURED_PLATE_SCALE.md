# Measured plate scale verification

The backend test suite passed 38 tests. Coverage included accepting a 27.5 cm
measurement on a dish upload, rejecting invalid measurements without
revoking a published dish, preserving jobs without a measurement, and
passing the recorded diameter to the exporter.

The saved TripoSR burger was exported with the default width and with a
27.5 cm test value. OpenUSD independently measured **24.00 cm** and
**27.50 cm** from the actual packaged vertex coordinates and stage units.
The original GLB still matched its recorded checksum.

An isolated app replay used the saved TripoSR mesh as its generation
fixture. The API accepted 27.5 cm, the worker exported USDZ, and the owner
approved and published job `f634be2f-14ff-47de-a9cf-d484483d1c3e`.
OpenUSD measured **27.50 cm** on the package fetched via the public URL.
The served package was 48,146 bytes with SHA-256
`0e589c4f379815c9516353f685ce4d8343ee8ed8e50d95ef213fff9cbb3b6e74`.
The same URL returned HTTP 404 after unpublishing.

Both widths validate the file-level scale. The value 27.5 cm was a test
input. The physical plate in the reference image was unavailable. A fresh
TripoSR integration attempt timed out before generation finished. The host
also stopped responding to new Ubuntu commands during the run. Physical
placement and scale measurements on the iPhone and Android are pending. Use the
[AR evidence record](../templates/AI_AR_EVIDENCE.md) for device verification.
