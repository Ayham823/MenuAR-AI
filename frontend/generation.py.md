# Version page view

Shows the opt-in COLMAP recipe, upload control, immutable run history, metrics, original and
prepared JPEGs, and the existing verified sparse viewer. This route is distinct from the historic
evidence ledger. Failed or interrupted runs show their inputs and status. The browser relies on
the Research loopback binding and workspace context rather than creating new operator grants. When generation is off, the page explains how to turn it on.

A finished run also shows the **next photos to take**: a map seen from above, a list in order and a form
that adds them to the same session ([capture plan](../backend/capture_plan.py.md)). A run made that
way shows what the added photos changed, next to the run they were added to.
