# Stage 08 operations and recovery

[CR-011](https://github.com/Ayham823/MenuAR-AI/issues/166) authorizes bounded development verification for Research & AI and the Master Control Center. The canonical service, SQLite store, artifact store and Stage 06 registry remain the sources of truth. The project-owned specialized food-to-3D model or integrated trained system remains the research objective. T4 FA-MONBV and T5 Learned Metric Scale retain their existing protocol.

```mermaid
flowchart LR
    req["Canonical and local workspace requests"] --> policy["Existing authorization and request bounds"]
    policy --> data["SQLite and committed artifacts"]
    policy --> events["Bounded process-local evidence"]
    events --> control["Scoped Control Center Monitoring"]
    data --> control
    train["Stage 06 registry and CPU runner"] --> data
    train --> logs["Redacted structured lifecycle events"]
    data --> snapshot["New synthetic snapshot under writer lock"]
    snapshot --> restore["Fresh verified synthetic restore"]
```

## Local operational evidence

The direct-loopback Control Center serves `GET /api/v1/workspace/control/operations` using the existing fixed read grant and current page context. The response contains local readiness, measured host and process resources, configured limits, owned jobs and attempt counts, and up to 12 recent request summaries. The shared in-memory ring holds 128 authorized Control events total and filters by exact scope and identity before returning any records. Public and unauthorized traffic is excluded from the ring. Research and Locked Test credentials cannot access the endpoint.

If the database cannot authenticate the current grant, the workspace fails closed. The public readiness probe can report service unavailability independently of the workspace.

Request evidence records a server-generated correlation ID, HTTP status, bounded category and elapsed time to response headers. The application excludes URL, method parameters, request and response bodies, credentials, direct scope/identity values and dataset or evidence contents. The Stage 06 runner emits an experiment artifact ID and attempt ID after recording a start, then emits terminal status, category, wall time, process CPU time, peak RSS and completed epochs after storing the receipt. A failed receipt has a separate event. Archived Stage 06 metrics, checkpoints, eligibility and promotion state continue to use its [registered foundation](../../06-training/stage-06/FOUNDATION.md).

Process CPU time and native RSS are process-wide. A request is timed by wall clock to response start, which excludes body transfer. Null native measurements display as Unknown. GPU capability reflects the installed build. CUDA is unavailable on the locked CPU wheel and unknown for an unrecognized build. It conveys no conclusion about physical GPU presence. Owned jobs count only persisted metadata. A job without a recorded attempt has no inferred worker status.

Application events go to `menuar.operations` and `menuar.training` at INFO. Use a local logging configuration to enable those categories in a development server. The disposable drill configures JSON message output by default. Use `--no-access-log` when launching the local preview to keep HTTP request paths out of the console. Logs and scratch outputs remain off Git. Aggregation, alerts, persistent audit retention and independent monitoring review remain future work.

Later addition: [DEV-11](../../handoff/DEV-11-OBSERVABILITY.md) adds a persistent local log, aggregates by route template and the Project Control page. The scoped endpoint above is unchanged.

## Enforced and cooperative budgets

| Control | Current enforcement |
| --- | --- |
| Request intake | Existing byte and schema bounds, and an async deadline for receiving a JSON mutation body. Defaults to 10 seconds. Timeout yields 408. This deadline excludes handler execution and synchronous compute. |
| Artifact size and storage | Existing per-artifact limit and a 256 MiB default committed-blob budget for one store. Admission runs inside the canonical SQLite publication transaction. Idempotent replays avoid charging again. A budget rejection returns 507 before file publication. |
| Storage outside committed blobs | Database, uncommitted staging, quarantine and filesystem overhead are outside the committed-blob ledger. OS quotas, per-scope quotas and full growth enforcement remain open. |
| Stage 06 training | Existing validated configuration caps the affine fixture at 300 epochs and 128 examples, with declared wall-time and peak RSS budgets. The runner checks budgets cooperatively between epochs and during replay. OS isolation and externally enforced CPU or memory quotas remain future work. |
| Paid execution | The estimate record preserves duration, rate, currency, provenance and computed minor units only if inputs are known. A rate estimate does not authorize spending. The drill admits local CPU only. Cloud, paid APIs and GPU execution are blocked by policy and have no dispatch path. |

Set `MENUAR_REQUEST_BODY_TIMEOUT_S` and `MENUAR_MAX_COMMITTED_BYTES` for the local server. A lower committed-byte budget blocks new publishes after the limit is reached while reads remain available. Existing files remain in place.

## Disposable backup and restore

Run from the locked project root. Create an existing scratch parent and provide a fresh child path.

```text
uv run --locked --no-sync python -c "from pathlib import Path; Path('.local').mkdir(exist_ok=True)"
uv run --locked --no-sync python -m backend.stage08_demo .local/stage08-recovery
```

The CLI creates its own synthetic source, reuses the Stage 06 affine fixture, then creates distinct `backup` and `restored` directories. It has no input for an existing database or the legacy archive. The backup holds the canonical writer lock while taking a SQLite backup through a separate read-only connection and verifying committed blob bytes. The version 1 manifest pins the database and sorted artifact IDs, sizes and SHA-256 digests. Keep its digest separately from the backup. The drill verifies the digest, canonical encoding, path shapes, SQLite integrity, foreign keys, migration hashes and inventory before creating the restore destination, then verifies the restored bytes again.

The drill checks an authenticated Control session round trip and the exact Stage 06 dataset, analysis, experiment, attempts, checkpoint and candidate pins. It then opens the restored research scope with its in-process synthetic grant, reads the dataset through the canonical registry and uses the Stage 06 runner to replay the registered checkpoint history and recompute review eligibility and scores. The verifier compares the candidate with the stored report and checks the restored database digest again. It creates no candidate, training attempt or other record during restored verification. Output carries a per-invocation run ID, code revision and manifest digest. The grant stays in process memory and only its hash is stored by the canonical database.

Snapshot limits are 128 artifacts, a 16 MiB database and 64 MiB combined payload, with a free-space precheck. The backup has a cooperative 15-second deadline. Checks occur after setup, lock acquisition, the SQLite copy, blob reads and writes, validation, digest preparation and staged manifest synchronization. The manifest is atomically published after the final check. A detected timeout leaves `manifest.json` unpublished, and retained scratch files cannot establish completion. A blocking call, SQLite's separate lock wait, the final rename or directory flush can exceed the cooperative time budget. Restore has size and free-space bounds and no elapsed deadline.

Dedicated scratch directories assume trusted processes and no concurrent external filesystem writes. Corruption, missing blobs, unpinned SQLite sidecars, unsafe IDs, unavailable capacity and existing destinations fail closed. Staging and quarantine are outside the committed snapshot.

This drill supports synthetic technical verification. Legacy archive custody, an independent restore witness and a separate physical or off-host backup remain tracked in the [Stage 02 verification](../../00-project/stage-02/VERIFICATION.md). No recovery action is exposed in the browser.

## Monitoring screenshots

The screenshots show live process and request observations from the disposable workspace. Job counts reflect the empty job inventory in that preview.

| Desktop | Mobile |
| --- | --- |
| [1440 × 1000](screenshots/monitoring-desktop.png) | [390 × 844](screenshots/monitoring-mobile.png) |
