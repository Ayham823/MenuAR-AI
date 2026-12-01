# Per-image evidence

Assembles `capture.image_evidence@1.0` records from stage outputs, revisions, timing/memory, reviewer corrections and run lineage. Availability and knowledge remain explicit.

**Dependencies.** Capture, spatial, reconstruction, decision, core and registry contracts.

**Verification.** Evidence tests cover missing fields, unavailable reasons, wrong-session state and rejection/failure without committed advancement. The [contract reference](../../docs/02-architecture/stage-04/AI-CONTRACTS.md) gives conventions and the full test context.
