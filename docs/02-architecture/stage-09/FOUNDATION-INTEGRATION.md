# Stage 09 foundation integration

A disposable CPU workflow connects authored capture to an incremental preview, per-image evidence, governed learning and two local read-only workspaces. The objective remains a project-owned specialized food-to-3D model or integrated trained system. [CR-012](https://github.com/Ayham823/MenuAR-AI/issues/168)

## Architecture

~~~mermaid
flowchart LR
    CLI["Fixture CLI or loopback preview"] --> API["Stage 05 versioned API"]
    API --> STORE["Canonical SQLite and private artifact store"]
    STORE --> WORKER["Synchronous local worker"]
    WORKER <--> ENGINES["Versioned E01–E06 adapters"]
    WORKER --> STORE
    STORE --> LINK["Research result and training lineage"]
    LINK --> RDLS["Stage 06 dataset, runner and candidate verifier"]
    RDLS --> STORE
    STORE --> RESEARCH["Fixed research reader"]
    STORE --> CONTROL["Fixed control reader"]
    RESEARCH --> EXPORT["Explicit synthetic aggregate projection"]
    EXPORT --> CONTROL
    STORE --> RECOVERY["Stage 08 synthetic snapshot and restore"]
    RECOVERY --> CHECK["Read-only lineage, replay and workspace verification"]
~~~

The driver calls the existing FastAPI application for model and configuration registration, PNG upload, capture submission, job creation and session closure. The trusted worker uses the canonical service port, the same store and the existing storage admission controls. Stage 09 requires no schema migration.

~~~mermaid
sequenceDiagram
    participant D as Fixture driver
    participant A as Canonical API
    participant W as Local worker
    participant S as SQLite and artifact store
    participant R as Stage 06 RDLS and runner
    D->>A: Submit authored view and create scoped job
    A->>S: Persist original bytes and exact pins
    D->>W: Process image with expected revision
    W->>S: Authenticate and bind job inputs
    alt Adapter interruption or failure
        W->>S: Record terminal failed attempt
        D->>W: Retry with next attempt
    else Adapter chain succeeds
        W->>S: Commit assessment, revision, evidence and attempt
    end
    D->>A: Register exact preview result and close capture
    A->>S: Validate geometry and accepted evidence
    D->>R: Register dataset revisions and linked target
    R->>S: Record training, checkpoints and candidate report
    D->>S: Snapshot, restore and verify lineage
~~~

Preparation binds one job to an image, parent revision, environment and code. It pins the staged artifacts before the processing transaction. Processing checks scope, pins and revision again. It commits assessment, optional revision and terminal evidence together. An adapter exception leaves the pending image and previous revision recoverable. Duplicate attempts return the original outcome after artifact checks, and a new attempt can resume processing. Each completed image records the executed engine order, exact model registration and revision, adapter and contract version, implementation and weight pins, and exact configuration registration and manifest. The accepted path runs E01–E06. A rejection runs E01 and E06 only. The job's configured E03 remains a planned binding on rejection. Injected failures are separately labeled attempt outcomes, and a fault hook cannot publish success under a registered adapter identity.

## Engine and knowledge boundaries

| Engine | Stage 09 evidence |
| --- | --- |
| E01 Capture | Authored 8 × 6 PNG, mask and screening evidence. The third view receives an authored rejection. |
| E02 Spatial | Authored intrinsics and camera-to-session pose in scene units, recorded as inferred with source pins. Depth and physical calibration remain unknown. |
| E03 Incremental reconstruction | One accepted view collects a checkpoint. The second produces a prism artifact. Two registered adapter identities demonstrably produce different geometry. The worker validates returned geometry, checkpoint and preview-criteria pins. |
| E04 Metric | Records needs-calibration status with unknown physical scale and dimensions. |
| E05 Quality | Records an inferred region and structural check. Scientific confidence, coverage and out-of-distribution observations stay unknown. |
| E06 Adaptive decision | Records an authored retake or an incomplete stop. The FA-MONBV contract retains five gain objectives and one capture-cost objective. Fixture utility is unavailable. |
| E07 Final reconstruction and E08 True-Scale AR | Existing contracts and regression coverage remain active. Both capabilities are separate and unavailable in the fixture. |

Worker wall time and process peak RSS are measured. Image bytes, geometry, assessment outcomes and the reference edge are authored. Camera, mask registration and reconstruction values are fixture inferences. Physical measurements, depth, materials, confidence and AR remain unavailable. Two views exercise the contract minimum. Scientific sufficiency and quality thresholds remain open.

## Result and training lineage

1. The result pins the exact preview revision and geometry SHA-256. A research-scoped origin record pins all three per-image evidence packets by ID and digest.
2. The origin binding ties the RDLS result source to that geometry digest. The result contributes an inferred scalar observable. A separately authored, paired reference provides its target. Project-authored synthetic rights are recorded. The scalar conversion applies only to this fixture.
3. Registered dataset revision 2 adds the linked capture target to its registered parent. Eight training and four validation records use distinct groups. Stage 06 runs its existing deterministic CPU procedure, identity baseline, interruption at epoch 80 and resume through epoch 240.
4. Read-only verification revalidates the result and registered origin, dataset and experiment, replays checkpoint history and recomputes the candidate report and scores. Review eligibility is synthetic. Promotion and rollback remain unavailable.

## Read access

The version 1 integration endpoint uses the same fixed server grants and exact browser context as prior workspace projections. Research and Control own separate identities, capture sessions and jobs. The trusted fixture operator must explicitly enable and authenticate both sides of the transfer. The stored research projection binds the exact per-result registered TrainingLink. Publication and reads resolve its canonical dataset, experiment, both attempts and the checkpoint chain, replay the candidate and derive the two counts, epochs, scores and eligibility. The verifier checks the full stored view against that recomputation.

Control receives a fixed aggregate. It keeps the exact research projection ID and SHA-256 and the authorized source identity behind the server boundary. On every read, a separate current server-held research grant must authenticate that exact source and reverify its evidence. The Control principal retains only its own permissions. Research identifiers, raw records, source digests and secrets stay out of the Control response. The disposable restore independently repeats this verification over the restored artifacts and registry before comparing the result with the source view.

| Workspace | Implemented views |
| --- | --- |
| Research & AI | AI Studio shows capture, revisions and image evidence. Experiments, Model Comparison and AI Evolution show scalar evaluation, baseline and review evidence. |
| Master Control Center | Registry, Configurations, Pipelines and Quality show its own fixture evidence. Datasets, RDLS, Training, Experiments, Comparison and Evolution show an authorized aggregate when enabled. Monitoring retains measured local resources and owned job counts. |

CR-008 keeps GPT and Claude manual and external. CR-010 retains two local workspaces and defers accounts and restaurant development. [Workspace boundary](https://github.com/Ayham823/MenuAR-AI/issues/165) · [Operations and recovery](../stage-08/OPERATIONS.md)

## Desktop and mobile verification

| Workspace | Desktop | Mobile |
| --- | --- | --- |
| Research & AI Studio | [1440 × 1000 viewport](screenshots/stage09-research-desktop.png) | [390 × 844 viewport](screenshots/stage09-research-mobile.png) |
| Control Center Training | [1440 × 1000 viewport](screenshots/stage09-control-desktop.png) | [390 × 844 viewport](screenshots/stage09-control-mobile.png) |
