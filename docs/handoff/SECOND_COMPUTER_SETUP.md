# Second-computer onboarding

> **Development paused — organization only.** Read [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) first. The instructions below apply after explicit owner resumption and any applicable scope approval; do not start work, install tools, run models, collect data or merge during the hold.

Use the current [CR-017 development runbook](../00-project/cr-017/DEVELOPMENT.md), [device profiles](../00-project/cr-017/DEVICE-PROFILES.md), [multi-device architecture](../00-project/cr-017/MULTI-DEVICE.md), [recovery](../00-project/cr-017/RECOVERY.md) and [two-host drill](../00-project/cr-017/TWO-HOST-DRILL.md). These govern exact commands, compatible profiles, roles and controls.

- Get your own authorized GitHub account/access and approved device, inspect OS, CPU, memory, GPU, disk and patch status. Preserve existing files. Clone independently; fetch current main and record SHA, verify locks and integrity. Do not use a snapshot as a writable clone.
- Use pinned CPU profile Python 3.12, uv 0.13.0, Node 22.17.1; use approved dependencies only. Follow the exact runbook for locked Python, lint/format, browser setup, the browser checks for the exact approved baseline, environment variables and fresh screenshot paths. Record test exit codes, versions and limitations. Reference counts are baseline-specific; do not force an old number on newer heads.
- Independent local writable data root, scratch, output and local grants; never reuse credentials or copy live database. Verify synthetic recovery in fresh roots following runbook.
- Exchange between two distinct physical hosts requires separate owner-approved participants, identities, scope, packet, digest and transport. Same-host tests do not complete acceptance.
- If the owner provides the historical ZIP, verify the separately supplied SHA-256, extract to an empty directory and run the included VERIFY_HANDOFF.py; do not transfer other private artifacts. Keep original archive intact. Its baseline is historical, so refresh GitHub before work.

Report the device profile, baseline and lock identities, tests, evidence and blockers in the assigned Issue without secrets. Do not start another student's work.
