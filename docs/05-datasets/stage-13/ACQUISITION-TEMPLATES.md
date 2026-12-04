# Blank acquisition forms and Stage 14 readiness

These unfilled forms are proposed planning aids. A later authorized operator fills them in a protected local store. Separate human identities, tokens, local paths and signatures from public documentation. The example at the end is invented and is not an import format.

For candidate settings and sizing, see the [operational scenarios](OPERATIONAL-SCENARIOS.md). For publisher metadata examples, see the [source receipts](SOURCE-RECEIPTS.md).

## Forms

| Form | Blank fields to record |
| --- | --- |
| Source and rights review | Record ID __ · owner/publisher __ · exact release, package and items __ · source locator/receipt date __ · metadata pin/digest and retrieval status __ · published or verified payload size/digest __ · pinned terms and scope __ · permitted acquisition/inspection __ · annotate/transform/render __ · train/validate/benchmark __ · derivative checkpoints/results __ · publish/redistribute __ · transfer/storage/retention __ · attribution/change notice __ · third-party limitations __ · rights reviewer/date/disposition __ |
| Venue, notice and consent | Restricted participant/venue alias __ · authorization basis __ · notice version/language __ · purposes __ · voluntary and optional sharing choices __ · collection/retention window __ · access and recipients __ · withdrawal process/contact __ · reviewer/version/date __ · restricted record pin __ |
| Session and capture plan | Dish group/state/recipe batch __ · category/components __ · collection scope __ · device/lens/operator/site/day alias __ · image grid/lens mode __ · frame and calibration pin __ · food stability and timing __ · modality/marker visibility __ · blocks/candidate poses/order __ · accepted-view/attempt/time caps __ · operator and reviewer __ |
| Per-attempt and failure log | Session/attempt/image/sequence __ · pre-state revision __ · candidate and feasible alternatives __ · input availability __ · capture time and elapsed update __ · movement/resource/retry __ · quality/acceptance status and reason __ · corrected or accepted artifact pin __ · resulting revision or failure __ · stop reason __ |
| Calibrate and register | Device/lens/focus/grid __ · calibration object and traceable dimensions __ · raw intrinsics and distortion __ · remap/registration pins __ · pose direction/frame/units __ · residuals and holdout check __ · drift/change/relocalization __ · validity/approver __ |
| Physical reference and uncertainty | Dish state and time __ · measurand, axes, boundaries and units __ · independent method and operator __ · instrument certificate/serial in private register __ · known-size verification __ · repeat readings/bias/operator variation __ · uncertainty terms/correlation/coverage __ · support mask and closure __ · eligibility per outcome __ · reviewer __ |
| Fixed target reference | Reference support ID and dish state __ · objective and eligibility decision __ · independent source/annotation pins __ · frame/units/registration rule __ · support samples/seed/mask/weights/denominator __ · held-view assignment and exposure audit __ · uncertainty and failure rule __ · before/after validity and gained/dropped area __ · evaluator version and authorization __ |
| Annotation, QA and correction | Original image/grid __ · taxonomy/annotation version __ · visible IDs/ignored area __ · class/mask adjudication __ · annotator/reviewer aliases __ · checked sample/agreement __ · defect/severity/disposition __ · prior/replacement digests __ · affected partitions and reason __ |
| Dataset split and lock | Scope/dataset/version/digest __ · dish/asset ancestry graph __ · pretraining and duplicate impact __ · folds/strata/seed __ · held groups __ · independent custodian and access authorization __ · stratification and exception rationale __ · freeze protocol/commit/lock/config/model/metrics/caps/reference pins __ · reviewer and log __ |
| Transfer, recovery and withdrawal | Exact scope and authorized sender/recipient __ · manifest size/digest __ · retention plan/revocation __ · storage/custody location reference __ · backup readback and fresh restore IDs __ · witness and permissions __ · dependent files/versions __ · incident, withdrawal or superseding record __ |

### Hypothetical evidence link

This is documentation only. Identifiers and values are illustrative. A future importer uses the reviewed canonical schema.

~~~json
{
  "record_kind": "hypothetical_stage13_attempt",
  "dish_group": "paper-example-only",
  "state": "unchanged-s01",
  "partition_example": "train",
  "attempt": 3,
  "media_status": "unavailable",
  "reference_status": "unavailable",
  "reason": "no capture or measurement performed",
  "geometry_gain": null,
  "scale_gain": null,
  "texture_gain": null,
  "coverage_gain": null,
  "semantic_gain": null,
  "capture_cost": null
}
~~~

## Stage 14 handoff checklist

| Proposed owner or reviewer | Required decision/evidence before future start | Status |
| --- | --- | --- |
| Project owner | Review the integrated draft and exact-commit CI, record Stage 13 registration and issue a separate Stage 14 authorization. Record outstanding CR-017 obligations and applicable prerequisites. | Open |
| Research lead and supervisor | Approve H-01–H-05 scope, candidate arms, meaningful margins, pairing, authorized development pilot and decision process for final sample size and sensitivity. | Open |
| Reference and capture leads | Approve device/scene strata, modality and caps, traceable calibration equipment, stable state requirements, independent reference methods, repeatability and acceptance criteria for later pilot. | Open |
| Rights/privacy and security reviewers | Record exact permitted sources and operations, notice/consent, authorized recipients and transfer restrictions, storage/retention and key access. Dispose held weights and incompatible terms only through separate authorization. | Open |
| Independent Locked Test custodian | Establish independent scoped storage, access and sealed partition plan. No access or actual Locked Test construction is part of S13. | Open |
| Archive custodian and human witness | Resolve separate encrypted copy, witnessed restore, native Linux/worktree follow-up and preserved legacy material without exposing credentials or moving restricted files. | Open |
| Engineering and data reviewers | Review current data contract limitations, qualified environments, outstanding physical-device acceptance, privilege boundaries, evidence forms, reproducible logs and stage budgets. Keep real data out of the synthetic-only foundation until later approved integration. | Open |

After a separate go decision, provide the approved forms, code/configuration pins, safety/privacy instructions, measurement and camera procedures, stop/quarantine conditions, budget and independent review owners to Stage 14. Stage 14 owns authorized collection, synthetic generation and partition artifact creation. Stage 15 owns later benchmarking. Stage 16 and Gate 01 own final selection. [WorkStages](../../00-project/references/MenuAR_AI_WorkStages.docx)
