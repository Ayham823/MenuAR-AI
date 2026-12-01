# MenuAR AI — unified execution plan and Stage 06 handoff

**Scope clarification — [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160):** GPT/ChatGPT and Claude are external manual tools only. MenuAR AI must not connect to them, use their SDKs or API keys, invoke them, fetch results remotely, or upload project data to them. A researcher may manually import exported results into RDLS subject to rights, provenance, pairing, split and reference eligibility. No direct provider integration or provider-specific scaffolding is in current scope; a future connection requires a separate owner-approved change request. Stage 06 remains synthetic-only.

**Active platform scope under [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165).** The Research & AI Platform and Master Control Center are the two active surfaces. User-facing accounts and all restaurant/commercial implementation, including menus, prices, orders, customer publishing and customer AR, are deferred until a separately authorized change. Research dish data, capture, 3D and research AR retain their existing scope. The earlier Stage 07 account and restaurant implementation and its evidence remain accessible at [historical commit `84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0`](https://github.com/Ayham823/MenuAR-AI/tree/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0). The original references and Stage 01 planning record retain their provenance. Academic impact review remains open where applicable.

**2026-12-01 · CR-007 · Owner-authorized provisional planning registration**

## Governing baseline and status

The owner authorized merging reviewed PRs #153, #155 and #157, consolidating the plan and entering Stage 06 while preserving scientific, engineering and archive controls. [CR-007](https://github.com/Ayham823/MenuAR-AI/issues/158) records the bounded decision. The original [Master](references/MenuAR_AI_Master.docx), [WorkStages](references/MenuAR_AI_WorkStages.docx), [Stage 01 requirements](stage-01/01.02-REQUIREMENTS.md), [master backlog](stage-01/01.06-MASTER-BACKLOG.md), [experimental protocol](stage-01/01.04-EXPERIMENTAL-PROTOCOL.md) and [governance](stage-01/01.09-GOVERNANCE.md) remain authoritative. This additive crosswalk does not rewrite the original research plan or imply formal independent acceptance.

| Registered package | Reviewed head | Merge commit |
| --- | --- | --- |
| [Stage 05](https://github.com/Ayham823/MenuAR-AI/pull/153) | 0d82613663ac6eac04c72980e1fe7cc64fe7e2e0 | ee147dc3bafe66e9add14ff9ea9d48843e028403 |
| [RDLS / CR-005](https://github.com/Ayham823/MenuAR-AI/pull/155) | f01491bb75869203f03363148b9eaf5c651d683d | 27947696b818d5e9dadb88af1cef2364b716d377 |
| [Evolvable architecture / CR-006](https://github.com/Ayham823/MenuAR-AI/pull/157) | b9bbd297486887dc67f07b53d9ff5ad3e7b36fa7 | 249b86fb87e00966a37f883788e2cfd42e53f7d2 |

The first five stages have been registered on main under owner-authorized limited transitions. Stage 05 has 18 tables, three migrations and eight persisted wire schemas. Its exact head passed 68 tests per Windows/Ubuntu runner ([CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/46686930258)); this is synthetic foundation verification, not independent scientific validation. Stage 06 implementation is not started by this document. See [Stage 05 verification](stage-05/VERIFICATION.md). RDLS and evolvable architecture are registered provisional designs, not implemented systems.

## Unified architecture and research priorities

Follow [Stage 04 architecture](../02-architecture/stage-04/ARCHITECTURE.md), [Stage 05 API](../02-architecture/stage-05/API.md), [RDLS](../06-training/RESULT-DRIVEN-LEARNING.md) and [evolvable architecture](../02-architecture/EVOLVABLE-ARCHITECTURE.md) under the CR-010 active surface decision. The two active surfaces use separate fixed server-owned read grants on an explicitly enabled direct loopback development launcher. Canonical authorization, purpose separation, historical audience policies and Locked Test custody still govern the backend. Eight engine contracts remain E01 Capture/Food, E02 Spatial, E03 Incremental Reconstruction, E04 Metric, E05 Quality/Evidence, E06 Adaptive Decision, E07 High-Fidelity Reconstruction, E08 True-Scale AR. Shared infrastructure includes AI orchestration, registry/adapters, data, training, evaluation, RDLS, storage and operational services.

The implementation priority is a project-owned specialized food-to-3D model or an integrated trained system. Candidate development will connect governed RDLS evidence and datasets to reproducible training, checkpoints, matched baseline evaluation, negative results and reviewed model evolution. Final choices and performance claims require the existing scientific protocol and gates.

Provisional architectural direction is a modular monolith with explicit domain/application/port boundaries and independently executable heavy workers; use measured migration triggers rather than premature distributed infrastructure. Local advisory models, hybrid geometry/generation and intelligent routing are optional candidates subject to licensing, feasibility and scientific comparison. GPT/Claude outputs may only enter through manual RDLS imports. Generated or teacher results do not become measured geometry. A multi-view preview requires two distinct accepted views and additional eligibility evidence; capture closure is distinct from processing completion. Structural evidence completeness is distinct from scientific verification, physical AR and public release.

Core research remains T4 FA-MONBV (five gains plus capture cost) and T5 learned metric scale. T1–T3 are study areas; T6–T8, including FAAR and appropriate transfer/continual learning, retain supporting classification. RDLS unifies result ingestion, reference-aware analysis, task-specific target generation and reviewed promotion; it does not introduce a ninth engine or mandate additional scientific contributions. Preserve independent physical references, uncertainty, pairing, licensing, dish/asset-group splits and all failed/negative runs. Locked Test is separate custody and approved frozen evaluation only, never available to training or ordinary research/restaurant roles. No automatic self-training of deployed models or unauthorized reuse of product captures.

## Stage crosswalk (original stage IDs and dependencies retained)

The following is the incremental extension to the original backlog; unchanged requirements and stage/gate dependencies still apply. S05 is now registered before S06 under CR-007, so S06 can reuse its scoped persistence/storage interfaces where useful. This is not a general change to the original dependency graph.

| Stage | Unified deliverable / addition |
| --- | --- |
| S01–S05 | Preserve merged baseline, reference hashes, contract versions, historical archive, research inventory, scoped API/DB/storage and integrity checks. Carry open reviews and restore/backup obligations. |
| S06 | Core data/training/evidence scaffold plus bounded synthetic RDLS contracts, import/reference metadata, target/metric provenance, baseline/checkpoint runner and report path. Local adapter and routing capability records only where needed to demonstrate extensibility; no external provider gateway or provider-specific contracts. |
| S07 | Shared design system for the two active local surfaces. Direct navigation, fixed read grants, typed read API, RDLS Learning Center, dataset, training/checkpoint, evaluation and model evolution foundations. Accounts and commercial development are deferred. |
| S08–S09 | Security, dependency/contract, recovery, cost and observability checks; integrate a synthetic fixture through relevant API, storage, runner, evidence and UI. No production claims. |
| S10–S12 | Literature/gap and open-source/model research including rights, multimodal advice, constrained hybrid fusion, teacher learning and model routing; check candidate evidence rather than assume novelty or quality. |
| S13–S14 | Approved acquisition/measurement protocol, rights, consent, paired data and independent ground truth; dish-disjoint partitions and lineage. |
| S15–S16 | Comparable development benchmarks, resource/cost feasibility, build/reuse and final reviewed architecture/model choices at G01. Optional experiments can be deferred with rationale. |
| S17 | Selected platform/worker orchestration and registry/storage/access integration; measured readiness and rollback. |
| S18–S23 | Engine implementation, evidence capture, per-region provenance and quality/scale checks; compare advisory contributions where warranted. |
| S24–S29 | Core matched NBV baselines, feedback labels, FA-MONBV and scale training, correction/stopping and controlled evaluation. |
| S30 | Supporting FAAR, transfer/teacher/pseudo-label or continual learning only if rights, data, compute and academic review support them. |
| S31–S33 | Final geometry/materials, conditional hybrid fusion, active research/control integration, reviewed research releases and physical AR verification. Commercial integration requires separate authorization under CR-010. |
| S34–S35 | Frozen independent evaluation, all negative findings, reproducibility, deployment/operational evidence, archive and handoff. |

G01 after S16, G02 after S20, G03 after S23, G04 after S29, G05 after S33, G06 after S34, G07 after S35 remain unchanged. The original Word files and original Stage 01 snapshot remain unchanged; this crosswalk is an additive change-control record.

## S06 bounded work packages

Proposed role lead R with A/P support; actual named owners, independent reviewer and applicable supervisor sign-off remain pending. Entry is owner-authorized under CR-007 after the reviewed package and this crosswalk are registered; no independent acceptance waiver. Keep implementation CPU-first using small synthetic fixtures, pinned dependencies and existing Stage 04/05 contracts.

| ID | Deliverable and minimum proof |
| --- | --- |
| S06.01 | Dataset/reference registry: stable IDs, manifests, source/rights status, synthetic purpose, group/split lineage and immutable hashes. Reject duplicate/leaking groups and unsupported rights or purpose. |
| S06.02 | Result/reference import scaffold: bounded synthetic bundle metadata, paired/unpaired distinctions, safe format/size checks and quarantine reasons. Do not implement arbitrary external file import or remote fetching. |
| S06.03 | RDLS domain records and service ports: provenance tiers, observed/inferred/unknown, alignment metadata, task-specific reference eligibility and explicit missing evidence; no new duplicate canonical store. |
| S06.04 | Result analysis and learning target contracts: deterministic small fixture analysis and error/gain/scale labels where supported; mask missing targets; teacher-only results must not claim measured truth. No unsupported geometry inference or numerical scientific thresholds. |
| S06.05 | Metrics/baseline registry: versioned metric definitions, units, inputs, limitations, failure/undefined outcomes; implement minimal exact fixture metrics and baseline runner to demonstrate comparison. Distinguish shape-only alignment and metric scale. |
| S06.06 | Pinned CPU training runner: a tiny illustrative supervised task on synthetic data, deterministic seed/config, bounded memory/time, explicit train/validation split; no real food model training, heavy weights, provider calls or claimed research improvement. |
| S06.07 | Checkpoints, resume and recovery: immutable content-addressed metadata, verify compatibility and digests, recover safe interruption and reject mismatched state. Avoid unsafe deserialization of arbitrary external checkpoints. |
| S06.08 | Experiment/report/evolution records: run, attempt, data/model/code/config/environment, metric outputs, resources, failures, comparison and promotion eligibility. Candidate only; reviewed promotion/rollback contract, not deployed weight changes. |
| S06.09 | Modular integration and guardrails: reuse Stage 05 APIs or repository/storage ports as appropriate; synthetic-only scope, no Locked Test or restaurant intake; isolate vendor/provider/SQL details from domain. Local mock adapter substitution and version tests; defer full job dispatch/worker implementation to applicable later stages. |
| S06.10 | Verification: preserve 68 previous tests, run new synthetic end-to-end, compatibility, permissions, corruption, split leakage, retry/resume and negative tests; Windows/Ubuntu CI, lint/format and lock checks. Document measured small-fixture runtime/RAM, limitations, requirements trace and open decisions. |

Acceptance: reproducible fixture from authorized manifest to task-specific targets, baseline, checkpoint and report with linked hashes; no false measured labels or promotion on incomplete evidence, no locked leakage, no unauthorized external transfer; corruption and failure recovery demonstrated; named reviewers and limitations recorded. No real dataset acquisition, paid/GPU training, production deployment, full UI, final choices, Stage 07 execution or legacy deletion. If a proposed addition exceeds foundation scope, record deferral and change request rather than silently implement it.

## Handoff and open obligations

Implementation must use a fresh isolated Stage 06 branch from the registered main and open a PR. Return file list, contracts, metrics and runner evidence, resource measurements, all tests and CI run, exact commit, limitations and PR URL. No independent human/scientific review is asserted by AI review or owner permission. CR-001–004 archive custody, human restore witness, separate physical/off-host backup and preservation remain outstanding; CR-005–006 and CR-007 retain academic/role-lead review, rights, resource and final decision obligations. No real Locked Test access or final model/architecture selection before S16/G01 and applicable later gates. The original scope and historical evidence are preserved.
