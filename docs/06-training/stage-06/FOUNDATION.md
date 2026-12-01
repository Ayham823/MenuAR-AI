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

Domain contracts use immutable Python records and the existing artifact-reference type. The archive adapter verifies the scope and research development purpose with the Stage 05 service. The stage namespace is recorded in the canonical scoped idempotency ledger. This distinguishes authorized research fixtures from ordinary uploads and protects an immutable version across operators in a scope. Disk bytes still pass the Stage 05 digest and availability checks. A separate database, HTTP route, credential provider or worker is unnecessary for this scaffold.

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

All stored packets use a schema name, exact schema version 1 and canonical JSON payload. A stage-local simulated manual export can retain its original UTF-8 bytes and hash. Inputs are bounded to 64 KiB per packet and 128 entries per manifest. Duplicate fields, unexpected shapes, nonfinite values and unrecognized versions fail decoding. Scientific thresholds remain outside the format.

| Record | Key invariants |
| --- | --- |
| Dataset manifest and entry | Scope, stable dataset ID and monotonic revision with exact predecessor reference. Each sample has a dish-group and bundle digest. Groups remain split-disjoint across the version chain. Training and validation only. |
| Source and manual fixture | Scope, sample, group, attribution, source version, origin and rights. Manual input is explicitly a synthetic fixture and its inferred or unknown measurement stays linked to the original bytes. Unresolved rights mask targets. |
| Bundle and reference | Separate observable result from reference material. Pair IDs and compatible frame and unit metadata are explicit. Reference roles distinguish independent physical, authored synthetic, reviewed correction, teacher and unknown sources. Only approved authored synthetic reference observations supervise this demo. |
| Analysis and target | Exact bundle and reference pins, observable and expected length in metres, signed residual, support and reference uncertainty. Unpaired, shape-only, mismatched-frame or unsupported records retain reasons and null expected values. |
| Future target contracts | FA-MONBV records five gains and acquisition cost separately with nullable missing objectives. The metric-scale record pins observable and reference lengths and reference evidence. Their final research algorithms are deferred. |
| Experiment and attempt | Exact dataset, analysis, config, algorithm, baseline, code, source, lock and runtime pins plus declared limits. Started attempts record outcome, prior checkpoint link, metrics when available, elapsed time, CPU time and peak resident memory. Invalid preflight inputs fail without creating a run attempt. |
| Checkpoint and candidate | Exactly two finite affine parameters and an epoch bound in JSON. Resume verifies the current checkpoint and the decreasing-epoch ancestor chain. The report recomputes pinned scores and distinguishes complete synthetic evidence for review from incomplete evidence. All candidates remain ineligible for promotion in Stage 06. |

The scalar fixture supports metre, centimetre and millimetre conversion on a named identical axis. A shape-only alignment is recorded but excluded from metric supervision. No coordinate fit, camera reconstruction or inference of unknown surfaces is exercised. The dish group is declared by the source and checked consistently through the manifest. Duplicate or incorrect physical grouping of future real data would need source review and independent split controls.

See the [example and limits](EXPERIMENT.md), [Stage 06 verification](../../00-project/stage-06/VERIFICATION.md) and [Stage 05 storage/access](../../02-architecture/stage-05/STORAGE-AND-ACCESS.md).
