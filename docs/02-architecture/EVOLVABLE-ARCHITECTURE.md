# MenuAR AI — Evolvable architecture and hybrid AI design v0.1

**Scope clarification — [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160):** GPT/ChatGPT and Claude are external manual tools only. MenuAR AI must not connect to them, use their SDKs or API keys, invoke them, fetch results remotely, or upload project data to them. A researcher may manually import exported results into RDLS subject to rights, provenance, pairing, split and reference eligibility. No direct provider integration or provider-specific scaffolding is in current scope; a future connection requires a separate owner-approved change request. Stage 06 remains synthetic-only.

Owner-requested proposal under [CR-006](https://github.com/Ayham823/MenuAR-AI/issues/156); baseline cc89783a2feb47f357e8107ad77d8129c586c8ab. Extends [Stage 04 architecture](stage-04/ARCHITECTURE.md), [contracts](stage-04/AI-CONTRACTS.md), [decisions](stage-04/DECISIONS.md), [platform routes](stage-04/PLATFORM-ROUTES.md) and [RDLS CR-005](https://github.com/Ayham823/MenuAR-AI/issues/154). Stage 05 [PR #153](https://github.com/Ayham823/MenuAR-AI/pull/153) remains independent; RDLS [PR #155](https://github.com/Ayham823/MenuAR-AI/pull/155) is separately under review. This is not runtime implementation, final architecture acceptance or evidence of performance. Preserve eight engines, three platforms, core T4/T5, 35 stages, seven gates and Stage 16/G01 decision.

## 1. Architecture quality objectives

Design for model/provider substitution, reproducibility, security, data integrity, recoverability, incremental delivery, portability, maintainability and measured scalability. Prioritize correctness of capture/revision/evidence and independent scientific evaluation over framework count. Start with a modular monolith and independently executable heavy workers; do not split every engine into microservices. Separate by proven isolation/resource/ownership needs. A single small deployment should be usable by the three-student team. No assumed CUDA on Iris Xe, hosted provider rights, external GPU or budget.

## 2. Logical components and dependencies

```mermaid
flowchart TB
  R[Research and AI Platform]
  C[Restaurant Platform - supporting]
  A[Private Master Control Center]
  R --> API
  C --> API
  A --> API
  API[Versioned API and identity/purpose policy] --> APP[Application use cases and domain modules]
  APP --> DB[Metadata repository port]
  APP --> ORCH[Durable workflow and job orchestration]
  APP --> PUB[Reviewed release projection and QR grants]
  ORCH --> Q[Queue and resource scheduling port]
  Q --> W[Isolated CPU/GPU/remote workers]
  W --> E[Eight engine contracts E01-E08]
  E --> AD[Approved adapters and model registry]
  AD --> M[Approved local or project-controlled model runtimes]
  EXT[Manually supplied external AI results] --> RD
  W --> ST[Artifact staging and digest verification]
  ST --> APP
  APP --> EV[Immutable evidence and lineage]
  EV --> RD[RDLS dataset/training/evaluation]
  RD --> REG[Reviewed candidate registry and promotion]
  REG --> AD
  LOCK[Separate Locked Test custody] -. approved evaluation only .-> RD
```

- Presentation: shared design tokens/components, typed API client, accessibility/i18n, loading/failure/readiness states, separate routes and authorization for Research, Restaurant and Control. A shared library does not grant shared privileges. Keep API projections audience-specific; no database or AI-provider credentials in browsers. Mobile capture/AR platform adapters can be added independently.
- Domain modules: identity and access; capture/session; reconstruction and metric/quality evidence; registry/configuration; jobs/workflow; artifacts; results/release; datasets/training/evaluation/RDLS; restaurant catalog/orders (supporting); administration/ops. Own invariants and data writes through service boundaries; no cross-module arbitrary table writes.
- Dependency direction: domain types and application use cases depend on contracts and ports, not FastAPI, SQL, model vendor SDKs, UI or queues. Infrastructure adapters implement repository/storage/queue/compute/provider ports; composition root supplies implementations. Keep existing Python contract names and versioning; introduce packages only when justified, with migration/compatibility tests. Avoid circular imports and a generic unbounded shared utility layer.
- Backend stays authoritative for identity, authorization, state and validation. CPU/GPU workers have constrained job capabilities, not administrator credentials. Training control plane and inference data plane share versioned metadata but have separate queues, budgets and access. Heavy workloads cannot block request handling.

## 3. Evolution path, not premature infrastructure

| Concern | Initial working baseline | Migration trigger and candidate path |
| --- | --- | --- |
| API/service | FastAPI modular application | Separate services only for measured bottlenecks, isolation or independent release requirements; preserve ports and versioned API. |
| Metadata | SQLite development, transaction constraints, migrations | Evaluate PostgreSQL when measured writer concurrency, durability or multi-instance requirements exceed SQLite. Verify migration counts, IDs, hashes, constraints and rollback on a copy. |
| Artifacts | Controlled local off-Git storage | Evaluate S3-compatible object storage for multiple hosts, retention, quotas and recovery; preserve immutable IDs and digest verification. No public raw buckets. |
| Jobs | Local durable DB-backed jobs/lease runner | Evaluate broker/queue and independent worker pools when latency, load or isolation warrants; use delivery/retry tests. Broker is not the source of canonical state. |
| Compute | CPU-first bounded fixtures | Add explicitly authorized CUDA/GPU or remote execution through capability negotiation, separate environment lock/images and measured resource/budget checks. |
| Deployment | Reproducible local CLI and containers where useful | Single host then independently scalable API/workers/storage, managed cloud or orchestration only with evidence and budget. Kubernetes is optional, not a capstone prerequisite. |

Migration must preserve historical records, scopes, lineage, replay and rollback. Candidate choices are not final vendor endorsements. Define concrete SLOs/load thresholds after development measurements at S08/S09/S15/S16; no fabricated capacity numbers. Keep Windows/Ubuntu foundation tests and isolated hardware integration tests.

## 4. Job and data integrity

Use explicit state machine for submission, screening, spatial acceptance, reconstruction revision and associated evidence; capture closure and processing completion remain distinct. Pin input revision, model/adapter/weights/config/code/environment/seed/partition before execution. Lease with expiration, heartbeat, fencing token and bounded retries; deduplicate logical commands and events with stable idempotency keys. Stage result/artifact bytes, validate scope, digest and predecessor, and commit eligible manifests/evidence transactionally; reject stale and duplicate completion. For a future distributed queue use transactional outbox/inbox or equivalent atomic intent and deduplication, and compensate/reconcile orphaned bytes. At-least-once delivery is expected; never claim exactly-once transport. Preserve failed attempts, cancellation, incomplete states, restore/replay and explicit human corrections; no silent overwrites or reclassification of inferred geometry. Distinguish metadata completeness from scientific correctness and production publication.

Version HTTP, engine, event, dataset, model and artifact manifests separately. Keep stable resource IDs; explicit compatibility matrix, strict untrusted decoding, schema migrations and fixture round-trip tests. Add nonbreaking fields only with defined defaults; breaking changes require versioned adapter/migration and deprecation plan. Old releases remain reproducible; never change historical interpretation in place.

## 5. AI extensibility and hybrid reconstruction

Local, project-controlled multimodal advisory interfaces under E01/E05/E06 may be evaluated later. External GPT/Claude use occurs entirely outside MenuAR AI; humans may manually import authorized results into RDLS, not directly into runtime decisions. Treat imported content as untrusted data, never executable instructions or geometry truth. Deterministic policy and geometry/scale validators make final state decisions. No external GPT/Claude gateway, automatic routing to them, API dependencies, or external provider-specific scaffolds in S06. Generic model adapters and runtime boundaries preserve future extensibility without implementing these connections.

Model registry records capabilities (engine, supported input/output formats, coordinate convention, licenses/weights, compute/memory, quality evidence and limitations), immutable revision and compatible contract. Candidate router first filters eligibility, rights, compute, input views and budgets; ranks eligible paths with measured validation evidence; log alternatives and fallback. Begin deterministic rules; learned routing is supporting only after RDLS data and matched comparisons. Pin route and versions per session/experiment; record any failover as a separate attributable attempt. Scientific comparator runs must not silently switch models.

Geometry path (e.g. COLMAP, VGGT, MapAnything candidates) produces registered multi-view geometry; generative path (e.g. TRELLIS/Hunyuan candidates) can propose texture or unsupported regions. An optional single-view generative illustration is explicitly speculative, not the valid multi-view preview. E03 requires two distinct accepted views plus actual coherence/eligibility evidence. Fusion in E07 is conditional: compare on common calibrated frames, protect observed geometry and physical scale, constrain changes to supported evidence or label as inferred, retain originals and change masks, reject conflicts and report unsupported regions. No invented unseen details certified as true. E05 combines deterministic checks, reference measurements where available, visual comparison and optional multimodal opinions; multiple correlated model judgments are not independent validation. E08 true scale requires physical device evidence, not appearance or GLB/USDZ syntax alone. RDLS imports approved results under CR-005 and generates task-specific learning targets; no automatic production weight updates.

## 6. Security, operations and developer experience

- Deny by default, object/tenant/audience/purpose authorization at API, repository, jobs, artifact grants and publication. Separate Locked Test custody and credentials; no training/ordinary research or restaurant reuse. Enforce explicit consent, retention and provider/weight/data terms. Secure local secret handling and environment injection; short-lived production credentials when implemented. Avoid secrets/images in logs. Bound parser/file sizes, decompression, memory/time; isolate unsafe formats and external tools; validate egress and tools. Threat model before deployment.
- Structured logs and tracing use correlation/session/job/attempt/revision/model IDs; metrics include queue lag, success/failure reasons, P50/P95 latency, RAM/VRAM, quality, budget usage, storage availability. Separate operational diagnostics from protected research outputs. Health/readiness, resource limits/backpressure, timeouts/circuit breakers, restore drills, quarantine and incident runbooks.
- Versioned migrations, environment locks, typed contracts, small clear modules, lint/format/type checks appropriate to implemented code, architecture/dependency checks, unit/contract/integration/security/failure/restore/load/E2E tests. CI on Windows/Ubuntu; explicit optional GPU/provider tests; do not require secrets for CPU CI. Review every change; dependency vulnerability/license checks, provenance and artifact integrity, immutable release version, rollback/compatibility notes.
- Shared MLOps registries and reproducible evaluation; keep training datasets, checkpoints and evidence outside Git with checksums, permissions, backups and restore verification. Separate synthetic, development and frozen Locked Test. Promotions require independent review, regression and resource checks; preserve all adverse results. No unsupported benchmark claims.

## 7. Work-stage allocation and acceptance

| Stage | Evidence and deliverable |
| --- | --- |
| S06 | Keep core runner/data/checkpoint and RDLS synthetic contracts modular; define local adapter and routing capability records only as needed for scaffold. No external provider gateway, calls or heavy training. |
| S07 | Shared UI design system, typed API access and Control Center shell; represent pipeline, model, learning and resource readiness truthfully. |
| S08–09 | Dependency boundary and compatibility tests; local job/evidence recovery and tenant/locked isolation; instrument baseline metrics, CI and synthetic full-path failure cases. |
| S10–16 | Compare candidate architectures, project-controlled models, geometry and generative paths, rights, performance, resources, cost and scientific methods; final ADRs and review at S16/G01. |
| S17 | Implement selected application/worker/registry/storage and access boundaries; evaluate load, replay and migration readiness. |
| S18–23 | Integrate selected engine adapters, uncertainty and geometry checks; validate multimodal advice vs deterministic baselines where warranted. |
| S24–30 | Train core T4/T5; supporting routing, teacher/FAAR/RDLS experiments only if reviewed and feasible; locked evaluation remains separate. |
| S31–33 | Conditional hybrid fusion, final assets/AR, private UI and reviewed public release. |
| S34–35 | Frozen scientific evaluation, operational/security/resource acceptance, reproducibility, migration and recovery handover. |

Required checks at applicable stages: replace a mock adapter without changing domain/use cases; replay pinned data with immutable version history; reject incompatible schemas, circular dependencies, wrong scope and locked access; ensure local model/worker failure and budget limit have safe fallback; prove stale worker cannot commit and duplicate events do not duplicate revision; crash/retry and restore tests; reject generated-region substitution for observed geometry; preserve metric/reference validity and report unknown; validate UI permissions and accessibility; measure concurrency and resource bottlenecks before service extraction; demonstrate migration and rollback on a copy if technology changes. Exact numeric thresholds, named owners/reviewers, costs, schedule, final technology choices and additional academic study approval are pending. Scope/capacity tradeoffs favor required core work; defer optional multimodal/routing/hybrid experiments with rationale if resources fail. Existing CR-001–005 archive and review obligations remain open.
