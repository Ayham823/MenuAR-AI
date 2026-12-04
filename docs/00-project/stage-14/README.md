# Stage 14 dataset collection execution plan

**Planning draft for owner and independent review.** CR-018 registered the Stage 13 protocol and authorized this planning package. Verified main is `e48302b7b37a5f91bbad895732ca2b6261f18ad2`. The operating status is planning only. Every operational release below needs a separate recorded decision. [Owner authorization](https://github.com/Ayham823/MenuAR-AI/issues/180) · [Registered Stage 13 protocol](../stage-13/README.md) · [WorkStages](../references/MenuAR_AI_WorkStages.docx)

Use an eligible, version-pinned external subset for attributes it already supplies. Use authored synthetic controls to automate geometry, pose, visibility and annotation checks. Reserve manual capture and independently measured real references for the unresolved metric, domain and generalization claims. Build the qualified dataset by dish or source family, retaining failed attempts, reference limits and documented reasons for exclusion. The Stage 14 output is a versioned dataset with separated Train, Validation and Locked Test. A subsequent Stage 15 decision governs benchmarking.

## Work packages and dependencies

| Work package | Tasks, accountable lead and evidence to review | Dependency |
| --- | --- | --- |
| 14.01 Readiness and authorization | Name the team and independent reviewers, approve operation scopes, confirm security/custody and disposition open risks. Owner signs the release register. | CR-018 and registered Stage 13 |
| 14.02 External sources | Compare item/attribute fit and overlap, pin release and rights by operation, propose bounded subsets and budgets. Data steward submits the sourcing and rights matrix. | Planning can proceed from metadata. Payload work waits for its own release. |
| 14.03 Intake design | Map canonical pins, storage and state changes. Specify bounded adapters, dry-run reports, idempotent commit, quarantine, validators and synthetic regression cases. Engineering lead submits design and later implementation request. | 14.01 plus exact source/operation boundaries from 14.02 |
| 14.04 Real pilot design | Assign eligible rig and modality, stable dish states, held views, independent reference operator, known standards, repeatability plan and attempt caps. Capture and reference leads submit distinct procedures. | 14.01, 14.03 qualification and operation-specific release |
| 14.05 Blender plan | Freeze asset/family and renderer profiles, analytic controls, cameras, pass semantics, seeded variants and queued work. Synthetic lead submits render and QA profiles. | 14.01, 14.03 qualification, component rights and separate release |
| 14.06 Pilot review | Review failure counts, usable references, paired uncertainty and cost dispersion. Supervisor and owner record go, hold or replan before scaling. | Future authorized feasibility evidence from 14.04 and 14.05, plus cleared intake where applicable |
| 14.07 Scaled collection and annotation | Size source, real and synthetic tracks by unmet objectives, class coverage and eligible independent groups. Review batches, annotate gaps, and preserve all outcomes. Data lead owns batch decisions. | 14.06 plus new scope, sample and resource approval |
| 14.08 Split and lineage | Define ancestry before enrollment or rendering. Allocate development groups with reproducible rules. Independent custodian seals the eventual Locked Test under separate authorization. Submit an aggregate leakage audit and version pins. | Split design starts with 14.02. Assignment and independent sealed construction require approved inputs and custody. |
| 14.09 Qualification, preservation and handoff | Sign task-level eligibility, verify freezes and restore, record residual risks and deliver a bounded Stage 15 handoff. Qualification lead and independent reviewers sign evidence. | 14.07, 14.08 and approved reproducible custody |

The package numbers subdivide the existing Stage 14. The plan retains all 35 stages, E01–E08, seven engineering and scientific gates, R-01–R-24, H-01–H-05, T4/T5, RDLS and supporting FAAR. Research & AI Platform and Master Control Center remain active. Restaurant and account development remain deferred. GPT and Claude remain manual external tools under CR-008. [Unified plan](../CR-007-UNIFIED-EXECUTION-PLAN.md) · [Scientific requirements crosswalk](REQUIREMENTS-CROSSWALK.md)

## Review documents

| Decision area | Plan |
| --- | --- |
| Readiness, release decisions, team roles and end-of-stage evidence | [Authorization, responsibilities and handoff](GOVERNANCE-AND-HANDOFF.md) |
| Candidate choice, source versions, task fit, subset cost and operation rights | [Dataset sourcing and permissions](../../05-datasets/stage-14/SOURCING-AND-RIGHTS.md) |
| Automated intake, format/lineage QA, failure recovery and qualification tests | [Intake and validation architecture](../../05-datasets/stage-14/INTAKE-AND-VALIDATION.md) |
| Equipment, development feasibility, measurement and conditional scaling | [Real pilot and scaling](../../05-datasets/stage-14/REAL-PILOT-AND-SCALING.md) |
| Authored scene families, cameras, passes and render budgets | [Blender generation design](../../05-datasets/stage-14/BLENDER-GENERATION.md) |
| Scaled annotation, task qualification, grouping and protected split | [Collection, qualification and partitions](../../05-datasets/stage-14/COLLECTION-AND-PARTITIONS.md) |
| Storage, verification, multi-device roles, preservation and CR-017 obligations | [Storage, access and recovery](../../05-datasets/stage-14/STORAGE-AND-SECURITY.md) |

**Review decision.** Approve the plan for planning use, request revisions, or hold. The decision register names the owner for each unresolved operational choice and the evidence needed to release it. Draft approval supplies no execution authority. [Decision register](GOVERNANCE-AND-HANDOFF.md#decisions-for-owner-and-supervisor)
