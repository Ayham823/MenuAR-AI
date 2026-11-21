# Measured plate scale verification

The backend test suite passed 38 tests. Coverage included accepting a 27.5 cm
measurement on a dish upload, rejecting invalid measurements without
revoking a published dish, preserving jobs without a measurement, and
passing the recorded diameter to the exporter.

The saved TripoSR burger was exported with the default width and with a
27.5 cm test value. OpenUSD independently measured **24.00 cm** and
**27.50 cm** from the actual packaged vertex coordinates and stage units.
The original GLB still matched its recorded checksum.

Both widths validate the file-level scale. The value 27.5 cm was a test
input. The physical plate in the reference image was unavailable. A fresh
TripoSR integration attempt timed out before generation finished. The host
also stopped responding to new Ubuntu commands during the run. Physical placement and scale measurements on the
iPhone and Android are pending. Use the
[AR evidence record](../templates/AI_AR_EVIDENCE.md) for device verification.
