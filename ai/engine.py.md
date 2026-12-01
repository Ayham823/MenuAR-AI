# Engine binding and execution

Defines eight request and response contracts and a typed adapter protocol. `execute` checks a pinned request/binding, invokes one adapter and validates the output or raises a classified error.

**Dependencies.** Registry and payload contracts. Python standard library.

**Verification.** Adapter and evidence tests exercise version mismatch, substitute bindings, the full synthetic handoff and classified failures. The [contract reference](../docs/02-architecture/stage-04/AI-CONTRACTS.md) gives conventions and the full test context.
