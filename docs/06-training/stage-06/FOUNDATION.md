# Stage 06 data, training and evidence foundation

Stage 06 adds a bounded synthetic research pipeline under [CR-007](https://github.com/Ayham823/MenuAR-AI/issues/158) and [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160). The eight engines and three platforms retain their existing contracts and scopes. [PR #161](https://github.com/Ayham823/MenuAR-AI/pull/161) is a separate, documentation-only scope clarification. GPT and Claude use stays entirely external and manual. The in-process RDLS intake accepts only the owned synthetic export format for this stage.

## Component boundaries

```mermaid
flowchart LR
    DEMO["Fixture CLI or synthetic caller"] --> REG["RDLS registry and target analysis"]
    REG --> RUN["CPU runner and review reports"]
    RUN --> B["Local baseline port"]
    REG --> P["Bounded record archive port"]
    RUN --> P
    P --> STORE["Stage 05 scope, SQLite and artifact service"]
    P -.-> MEM["In-memory tests"]
    B -.-> ALT["Identity or zero fixture baseline"]
```

Domain contracts use immutable Python records and the existing artifact-reference type. The archive adapter verifies the scope and research development purpose with the Stage 05 service. The scoped idempotency ledger separates generic research storage from canonical registry bindings made by trusted in-process code. A generic write with the same key or the same bytes cannot stand in for a bound record. The archive protects binding immutability across operators in a scope, and the underlying artifact service checks disk bytes and availability. Stage 06 adds no HTTP registration surface. The ledger records provenance within this trusted application boundary and provides no independent attestation against privileged code or database writes.

## Research data flow

```mermaid
flowchart LR
    S["Owned synthetic source and simulated manual JSON export"] --> I["Scope, format, rights and hash checks"]
    I --> M["Versioned dish-group manifest"]
    M --> E["Pairing, unit and reference eligibility"]
    E -->|eligible| T["Pinned supervised scalar targets"]
    E -->|insufficient| U["Masked targets and reasons"]
    T --> F["Seeded train split fit"]
    F --> C["Immutable JSON checkpoint and resume"]
    C --> V["Validation metrics and matched baseline"]
    U --> V
    V --> R["Attempt and candidate report"]
```

## Record contracts

All stored packets use a schema name, an exact schema version and a canonical JSON payload. Checkpoints use version 2 and the other Stage 06 packets use version 1. A stage-local simulated manual export can retain its original UTF-8 bytes and hash. Inputs are bounded to 64 KiB per packet and 128 entries per manifest. Duplicate fields, unexpected shapes, nonfinite values and unrecognized versions fail decoding. Scientific thresholds remain outside the format.

| Record | Key invariants |
| --- | --- |
| Dataset manifest and entry | Reads and ancestry require the exact registered revision pins. A sample ID keeps its dish group and partition throughout the ancestry, including when a later revision reintroduces it. Reused bundle and source bytes retain their exact pins. New evidence can be pinned under the same stable identity. Training and validation only. |
| Source and manual fixture | Scope, sample, group, attribution, source version, origin and rights. Manual input is explicitly a synthetic fixture and its inferred or unknown measurement stays linked to the original bytes. Unresolved rights mask targets. |
| Bundle and reference | Separate observable result from reference material. Pair IDs and compatible frame and unit metadata are explicit. Reference roles distinguish independent physical, authored synthetic, reviewed correction, teacher and unknown sources. Only approved authored synthetic reference observations supervise this demo. |
| Analysis and target | Exact bundle and reference pins, observable and expected length in metres, signed residual, support and reference uncertainty. Unpaired, shape-only, mismatched-frame or unsupported records retain reasons and null expected values. |
| Future target contracts | FA-MONBV records five gains and acquisition cost separately with nullable missing objectives. The metric-scale record pins observable and reference lengths and reference evidence. Their final research algorithms are deferred. |
| Experiment and attempt | The registered experiment pins the dataset, analysis, config, algorithm, baseline, code, source, lock and runtime. A separate start record binds the attempt ID and resume/interruption inputs before fitting. The terminal receipt records outcome, checkpoint, available metrics and resource measurements. Invalid preflight inputs fail before the new start record. |
| Checkpoint and candidate | A checkpoint binds its generating attempt, exact ancestor, epoch and two finite parameters. Verification enforces every required interval and exact resume link, then replays the seeded fit and compares each recorded state. Candidate review also requires a registered terminal receipt, its own checkpoint or an explicit resume of already completed work, and recomputed scores. All candidates remain ineligible for promotion in Stage 06. |

The scalar fixture supports metre, centimetre and millimetre conversion on a named identical axis. A shape-only alignment remains excluded from metric supervision. The fixture exercises scalar fits only. Dish groups are declared by the sources and checked within one registered dataset ancestry. Detecting renamed or near-duplicate physical dishes, checking across independently registered datasets and reviewing real split assignments require separate controls.

See the [example and limits](EXPERIMENT.md), [Stage 06 verification](../../00-project/stage-06/VERIFICATION.md) and [Stage 05 storage/access](../../02-architecture/stage-05/STORAGE-AND-ACCESS.md).
