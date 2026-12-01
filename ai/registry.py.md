# Registry pins

Defines model revision, engine, artifact and device declarations, an in-memory exact-revision resolver and a config pin. The caller supplies a trusted model snapshot.

**Dependencies.** Core contract primitives.

**Verification.** Adapter tests cover duplicate revisions, unknown models and mismatched implementation/version/device. The [contract reference](../docs/02-architecture/stage-04/AI-CONTRACTS.md) gives conventions and the full test context.
