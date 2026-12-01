# Shared contract primitives

Defines envelope versions, artifact identity, value provenance and evidence availability. Constructors accept in-process Python values and validate their critical invariants.

**Dependencies.** Python standard library.

**Verification.** Test schema/version mismatch, unknown values, digests and unavailable reasons in the adapter and evidence suites. The [contract reference](../../docs/02-architecture/stage-04/AI-CONTRACTS.md) gives conventions and the full test context.
