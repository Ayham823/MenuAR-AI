# Authorization, responsibilities and Stage 15 handoff

Status for this package is **planning only**. Use the Stage 13 blank forms as review inputs. Keep personal identifiers, consent records and signed attestations in the appropriate private stores. The project issue and pull request can carry the approved public decision, exact evidence pins and status. [CR-018](https://github.com/Ayham823/MenuAR-AI/issues/180) · [Stage 13 readiness forms](../../05-datasets/stage-13/ACQUISITION-TEMPLATES.md)

## Team responsibilities

| Role to appoint | Accountable work | Independence or access constraint |
| --- | --- | --- |
| Project owner | Names staff and backups, confirms authority and budget, signs each later release, records owner-controlled GitHub review | Review an exact commit and applicable independent sign-offs before any operational release. |
| Research lead and supervisor | Designs estimands and comparisons, sets population, effect/precision targets, thresholds, failure rules and sample/scaling decisions | Supervisor independently reviews the pilot evidence, denominators, uncertainty and claims. |
| Data steward | Candidate inventory, source/version pins, approved batch queue, group mapping and release manifests | May stage only allowed scope and purpose. Rights reviewer grants operation clearance. |
| Rights and privacy reviewer | Terms, consent, permitted operations, retention, downstream reuse and withdrawals | Review actual provenance and specific operations. Consent mapping has separate restricted custody. |
| Engineering and security leads | Adapters and tests, provision approved hosts, access, quotas and audit, validate restore constraints | Separate permission review from running intake. Windows restricted-work eligibility remains open. |
| Capture lead and operator | Rig qualification, food state and attempt history, operator instructions and safe handling | Capture team has no need for sealed reference values or Locked Test. |
| Reference operator and independent reference reviewer | Measurements, uncertainty, registration, closure, held views and task eligibility | Independently verify standards and approve references without seeing pipeline predictions or comparator performance. |
| Synthetic lead | Approve scene packets for rendering, authored geometry and passes, resource receipts and known-case QA | Review of source rights and analytic controls precedes scene eligibility. |
| Annotation lead and adjudicator | Taxonomy, seed-label audit, assignment and blind adjudication | Adjudicator reviews evidence independently. An annotator cannot pass their own disputed labels. |
| Independent Locked Test custodian | Separate group allocation, storage, keys, access and eventual evaluator receipts | Distinct from model selection/tuning, routine development access and public reporting. |
| Backup custodian and independent human witness | Scoped encrypted preservation, integrity readback, witnessed fresh restore | Witness independently checks identity, integrity and lineage and signs the disposition. |

Record role alias, named accountable person in the controlled roster, substitute, scope, conflicting roles, sign-off and date. A small team may combine routine tasks after review if independent measurement, adjudication, rights, custody and witnessing remain credible. An unstaffed or conflicted independent role keeps the affected operation on hold.

## Operational release sequence

| Future release | Required decision record before work | Stop condition |
| --- | --- | --- |
| Prepare tooling or fixture tests | Owner engineering scope, design and contract review, approved CPU environment, synthetic fixtures and permitted local root | Unapproved dependency, destination, contract change or nonfixture input |
| Ask for gated access or accept external bytes | Separate approval for access request and acceptance as applicable, exact publisher release, object/bytes allowlist, permitted operations, license/consent, storage/security and withdrawal review | Missing grant, identity, size budget, security capacity or source components |
| Real development feasibility | Owner and supervisor approve design and safety, named independent reference roles, data capture authority, qualified instruments, recipient scope, approved limits and recovery | Unsafe handling, loss of state/calibration/consent, scope or budget breach |
| Blender development feasibility | Owner and supervisor approve profile and worker, asset-by-asset rights, known-case QA and render quotas | Unknown asset, mismatched profile, invalid analytic test or quota breach |
| Expand a collection track | Supervisor approves scientific design and stop rules. Owner reauthorizes exact cohort, resources, purpose, scope and batch plan with relevant independent reviewers. | Pilot disposition lacks sufficient qualified support, or projected workload/rights exceed approved limits |
| Construct and seal Locked Test | Separate owner release, independent named custodian, approved group policy and away-from-development storage, keys and audit | Any overlap, access breach, mutable scope or missing separate custodian |
| Release qualified dataset to Stage 15 | Stage 14 acceptance below, explicit handoff decision and separate Stage 15 authorization | Missing qualification, sign-off, exception disposition, recovery or breach of authorized scope |

Use a release record with operation and version, allowed artifacts/scope and recipients, controls and conditions, expiry or stop, evidence digests, review role/signature, timestamp and decision. At expiry, hold new work and review outstanding partial outputs. A future release never expands rights beyond the exact signed scope.

## Decisions for owner and supervisor

Every decision is open for this draft. Reviewer acceptance of the document can proceed while operational decisions remain pending.

| Decision | Proposed direction for review | Required approval and evidence |
| --- | --- | --- |
| D01 Release sequence and staffing | Separate tooling, source, real, synthetic, scale, Locked Test and handoff approvals | Owner names role holders, independent reviewers and approved signing process. |
| D02 External order and subset limits | Review targeted Nutrition5k RGB/RGB-D first for overlap-resistant intake and FoodKit object subset for externally measured volume. Hold unavailable or uncleared sources. | Owner, steward and rights reviewer name exact objects, measured bytes, purpose and retention. Resolve FoodKit whole-archive alternative, or skip. |
| D03 Host and handling | Local CPU validation with approved devices, no restricted source on unqualified Windows hardware. Existing verified equipment first. | Owner, security and reference leads confirm patch/space/rights, instruments and safe, approved collection. |
| D04 Feasibility and modality | 6 ordinary A dishes, 6 stress B dishes and 4 unrelated Blender families as an illustrative low-cost development option | Supervisor approves measurement workflow, feasible matched strata, blinded roles, criterion bands, controls and reserve budget before release. |
| D05 Synthetic profile and implementation | Versioned CPU-first fixture baseline, separate optional render profiles, automated plus sampled independent QA | Owner and supervisor approve renderer/asset profile, rights and reproducibility criteria. Engineering reviews contract changes. |
| D06 Scaling and qualification | Allocate by independently eligible groups and scientifically meaningful margins, adapting only from development evidence | Supervisor and owner approve attrition, eligible outcomes, comparisons, annotation scheme, release criteria and batch spend. |
| D07 Protected evaluation | Independent sealed split, with one later authorized confirmatory opening after preregistration | Owner, supervisor, rights/security and custodian approve independence, exclusions, overlap policy and aggregate reporting. |
| D08 Custody, recovery and transfer | Separate protected volumes and custodians, verified snapshots and independent readback. Exports limited to separately cleared scope. | Owner, security and custodian approve device/locations, rights-compatible retention, witness and restore objectives. Keep CR-017 open. |
| D09 Stage 15 boundary | Deliver only qualified dataset and reproducibility artifacts with unresolved claims stated | Owner and supervisor approve version, estimands, executable scope and any separate Stage 15 access. Gate 01 remains after Stage 16. |

## Stage 14 acceptance checklist

All entries are pending. A later reviewer records **pass**, **hold** or **replan**, exact dataset/version and evidence pins, date and signer. The listed comparisons are eligibility checks from the protocol. Threshold values and limits require the appropriate prior approval.

- [ ] Enrollment, bytes, transformations and recipients match signed releases, source components, consent and permitted purposes. Record rights holds and exceptions.
- [ ] Intake formats, digests, file sizes, lineage, quotas, rollback and isolation pass with reviewed evidence. Record quarantines and outstanding incidents.
- [ ] Real and Blender development feasibility are reviewed independently. Record bias/repeatability, stable state, analytic pass checks, error budgets, failure denominators, caps and resource feasibility before expanding any approved track.
- [ ] Scaled versions meet approved independent group targets, coverage and annotation agreement by task, modality and stratum. Retain attempts, negative outcomes, corrections and insufficiencies.
- [ ] Task-specific reference pins and uncertainty qualify approved T4/T5 targets. Record eligible RDLS/FAAR roles and documented exclusions.
- [ ] Train and Validation are group-disjoint. Independent custodian attests the authorized Locked Test is sealed and remains isolated. Leakage and pretraining overlap status is recorded.
- [ ] Canonical manifest, code/configuration, rights, calibration, QA and split evidence are pinned. Qualified bytes and lineage restore in a fresh scoped root with independent readback and witness for the approved scope.
- [ ] Owner and independent reviewers accept scope and residual risks. Log unresolved CR-017 and restrictions on downstream uses. Record Stage 15 disposition separately.

## Stage 15 handoff conditions

Hand off one immutable qualified version and its approved use scope, source and rights history, split-manifest pins and aggregate distributions, task/reference coverage, held-view/support pins, exclusions and missingness, capture/annotation/calibration reports, code/configuration/lock IDs, CPU/device profiles, resource estimates and restore attestation. Include the fixed comparator conditions and open questions carried from Stage 10–13, plus any explicitly rejected evidence. The independent custodian retains eventual Locked Test contents and keys. The recipient verifies version/digest and permitted operations before any separately authorized Stage 15 work. Record restricted data, weight/model and disallowed benchmark cases as holds. Final selection belongs to Stage 16 and Gate 01. [Stage 10 research protocol](../../07-experiments/stage-10/PROTOCOL-PROPOSAL.md) · [WorkStages](../references/MenuAR_AI_WorkStages.docx)
