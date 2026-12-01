# Stage 04 provisional system architecture

The [Master](../../00-project/references/MenuAR_AI_Master.docx), [WorkStages](../../00-project/references/MenuAR_AI_WorkStages.docx), [Stage 01 requirements](../../00-project/stage-01/01.02-REQUIREMENTS.md), and [Stage 03 research](../../01-research/stage-03/COMPARISON-MATRICES.md) define the design inputs. The decomposition and runtime behavior are proposed. The [Python contracts](AI-CONTRACTS.md), registry fixture and adapter invocation are implemented. Stage 16 and Gate 01 control final choices.

## Component diagram

```mermaid
flowchart TB
    RAP["Research and AI Platform"]
    RP["Restaurant Platform (supporting)"]
    MCC["Master Control Center"]
    POLICY["Identity, tenant, purpose and publication policy"]
    SESSION["Capture and session service"]
    ORCH["AI Pipeline Orchestrator"]
    QUEUE["Worker jobs and checkpoints"]
    PINS["Versioned configuration and model registry"]
    PLUGINS["Approved adapter catalog"]
    EVIDENCE["Evidence and lineage"]
    ART["Controlled artifact storage"]
    EXP["Dataset, training and evaluation services"]
    LOCK["Separate Locked Test custody"]
    RAP --> POLICY
    RP --> POLICY
    MCC --> POLICY
    POLICY --> SESSION
    POLICY --> EXP
    POLICY --> EVIDENCE
    SESSION --> ORCH
    ORCH --> QUEUE
    PINS --> ORCH
    PLUGINS --> QUEUE
    QUEUE --> EVIDENCE
    EVIDENCE --> ART
    EXP --> PINS
    EXP --> EVIDENCE
    LOCK -.->|"approved evaluation snapshot only"| EXP
```

## Engine and dependency diagram

```mermaid
flowchart LR
    EVENT["Immutable capture event"] --> E01["E01 Capture and Food"]
    E01 -->|"screened view"| E02["E02 Spatial"]
    E01 -->|"rejection"| PROOF["Commit decision and evidence"]
    E02 -->|"spatial acceptance"| E03["E03 Incremental Reconstruction"]
    E02 -->|"rejection"| PROOF
    E03 --> E04["E04 Metric"]
    E03 --> E05["E05 Quality and Evidence"]
    E04 --> E05
    E04 --> E06["E06 Adaptive Decision"]
    E05 --> E06
    E06 --> PROOF
    PROOF -->|"capture, retake, correction or calibration"| EVENT
    PROOF -->|"eligible completion snapshot"| E07["E07 Final Reconstruction"]
    E07 --> E08["E08 True-Scale AR"]
    E08 --> PUB["Reviewed, versioned publication projection"]
```

| Engine | Owns | Boundary and trace |
| --- | --- | --- |
| E01 | Capture guidance feedback, image admission, preprocessing, food and component masks | Capture events and screening records with original lineage. E01 pass proceeds to the spatial gate. R-03/04 |
| E02 | Intrinsics, pose, depth, coordinate alignment and coherence | Spatial acceptance with calibration and pose or evidence-based rejection. Keep correspondence, occlusion and deformation metadata. R-05 |
| E03 | Accepted-image checkpoint history and fast preview | Accepts final spatial admission and the preceding state. The revision counts distinct accepted images. Multi-view preview requires at least two accepted images and evidence that configured sufficiency and quality criteria were met. R-06 |
| E04 | Metric anchors, learned scale and consistency | Distinguishes estimated dimensions from verified scale. Calls for calibration through E06 when evidence is insufficient. R-07 |
| E05 | Continuous checks, component quality, calibrated uncertainty and evidence mapping | Seven confidence dimensions, component records, OOD and observed/inferred/unknown region support. R-08/24 |
| E06 | Next view or action, explanation and stopping | Five gains and capture cost, ranked options, evidence, alternatives, retake/correct/calibrate and complete/incomplete stop. R-09/12/15/16 |
| E07 | Final geometry, materials and export validation | Refinement, topology, UV/PBR and color evidence tie to the frozen accepted-state snapshot. R-10 |
| E08 | Unit/axis export and AR delivery evidence | Web 3D, WebXR, iOS Quick Look and Android Scene Viewer with asset-bound device checks. R-11/20 |

E01 and E02 rejections still reach the decision/evidence path. The orchestrator can ask E06 for a retake without inventing metric and quality reports. Pre-preview collection has accepted-view state but no preview geometry. After the first preview, accepted frames produce comparable snapshots and change evidence. Reasons for completing, stopping incomplete or refusing finalization stay available. E07 and E08 run off the fast update path. Finalization eligibility for a 3D asset and readiness for a true-scale AR claim require separate evidence.

## Orchestrator and worker lifecycle

The proposed orchestrator owns dependencies, acceptance, idempotency, state revision and evidence assembly. Engine adapters operate on versioned records and a pinned context. A worker leases a bounded job with one model/config/environment snapshot and returns a result or classified failure. Persistence, scheduling and public endpoints belong to later work.

| State or transition | Responsibility and recovery |
| --- | --- |
| Received → queued | Persist immutable original and submission metadata before acknowledging. Scope the idempotency key to tenant or research space, session, submission and operation. Match an existing request by content and reject conflicting reuse. Pin dependencies once. |
| Queued → leased → running | Lease with a fencing token and renewable expiry. Check dependency and previous revision before execution. Hold newer accepted work until the predecessor resolves. Record actor, purpose, run ID, image, revision, attempt and resource budget. |
| Running → result staged → committed | Validate artifact digests, input/output identity and schema. Stage artifacts privately. Commit the accepted-image revision and evidence atomically against the expected predecessor and fence token. Readers resolve committed manifests only. Duplicate or stale deliveries cannot publish twice. |
| Running → retry pending or failed | Retry only recognized transient faults within an approved budget. Preserve attempt diagnostics and last committed checkpoint. A schema mismatch, foreign result or incompatible adapter stops the attempt before publication. Unclassified runner failure requires diagnosis. |
| Cancel, timeout or lease expiry | Fence late workers, retain the last verified state, and requeue only if policy allows. Derive cleanup from staged references and retention policy. Operator resume pins a compatible checkpoint and records provenance. |
| Restore or replay | Verify manifest digests, model/config/code/environment pins and source rights. Replay into a new run linked to the original. Corrections append attributable evidence and preserve earlier artifacts and results. A correction alone adds no accepted-image reconstruction revision. |

Observability should connect capture, session, job, attempt, configuration and evidence IDs. Record outcome codes, queue and processing time, P50/P95 updates, memory, retries, timeouts and restore checks. Logs record diagnostics at appropriate visibility and leave raw images, locked metrics and secrets in their governed stores. An expected image rejection is a business outcome. Adapter faults and invalid contracts are execution failures and carry no successful output.

## Configuration, registry and research boundaries

- Pin the configuration revision, model registration and implementation digest per invocation. A future profile manifest should include graph dependencies, I/O versions, transforms, calibration, compute limits, budgets, decision settings and data-purpose restrictions. Changes require validation and review. Rollback chooses a recorded immutable revision.
- Resolve plugins from a reviewed catalog. Validate adapter ID, engine, version, implementation digest, compute capabilities and artifact rights before enabling a variant. The Python fixture injects a trusted object and validates the declared pins. Process isolation, download verification, signing, and runtime authorization are deployment responsibilities for later stages.
- Dataset management owns rights, reference methods, dish grouping and split identity. Training consumes authorized training data and publishes only candidate checkpoints with lineage. Development evaluation compares candidates under frozen fixture/validation settings. Keep Locked Test assets and detailed outcomes in a separate custody boundary and admit only an explicitly approved frozen evaluation run. Product captures never enter research datasets by default.
- Evidence records link exact data, dataset and split, code, model, weights, configuration, experiment, attempt, preprocessing and artifacts. Store large bytes outside Git with digest, controlled access, retention, backup and restore checks. Authorized interfaces read purpose-specific projections of shared canonical records. Publication carries an explicit resource and release ACL rather than exposing internal paths.

See the [platform maps](PLATFORM-ROUTES.md), [contract reference](AI-CONTRACTS.md), [ADRs and unresolved decisions](DECISIONS.md), and [verification report](../../00-project/stage-04/VERIFICATION.md).
