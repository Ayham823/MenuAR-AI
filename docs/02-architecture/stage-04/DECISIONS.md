# Stage 04 provisional architecture decisions

The following ADRs record the working assumptions used by the Stage 04 package. Final build, reuse and architecture decisions follow S16 and Gate 01. Requirement IDs refer to [Stage 01](../../00-project/stage-01/01.02-REQUIREMENTS.md), and OQ IDs refer to the [Stage 03 register](../../01-research/stage-03/OPEN-QUESTIONS.md).

| ADR | Provisional decision and alternatives | Rationale and consequences | Trace |
| --- | --- | --- | --- |
| 04-01 | Use eight typed engine boundaries and a pinned registry. Considered direct coupling to vendor runtime objects or choosing a distributed interface now. | Standard-library records keep the synthetic suite light and leave device/backend choices open. A separate wire mapping and migrations will be needed before persisted interoperability. | R-02/13/18, OQ-02/11 |
| 04-02 | Normalize camera inputs to a named right-down-forward camera and right-handed Y-up session frame. Carry explicit scale and adapter conversions. Considered forwarding external camera conventions verbatim. | A common basis supports composition and failure checks. Every adapter must justify its axis and unit conversion, calibrations and transform direction. | R-05/07/17, OQ-03/05/09 |
| 04-03 | Preserve collecting and preview states and atomic evidence publication across worker retries. Considered mutating the latest preview in place. | Immutable checkpoints support audit and deterministic recovery. Write coordination needs fencing, expected revision checks and storage design in subsequent stages. | R-06/08/19/23/24, OQ-04 |
| 04-04 | Share canonical logical services, enforce object-level authorization and issue scoped publication grants. Keep the commercial surface supporting. Considered reusing research routes for restaurant capture or duplicating storage and admin. | Explicit audience, purpose and ownership checks constrain reuse. Design tenant, public and locked-test enforcement and verify direct, async and asset paths later. | R-18/20/21/22, OQ-09/10 |
| 04-05 | Require independent scale and device-linked export evidence before asserting a true-scale result. Considered letting successful model/export completion certify scale. | A versioned preview or display-ready asset can be useful before physical acceptance. Native checks and approved criteria remain necessary. | R-07/10/11/17, OQ-05/09 |
| 04-06 | Model FA-MONBV objectives and actions with explicit unknowns. Keep reference-grounded evaluation separate from runtime. Considered a single opaque utility field. | Independent gains, capture cost and evidence make ablation and abstention possible. Normalize and calibrate with a later reviewed policy. | R-09/12/15/16, OQ-06/07 |

## Open decisions for review

| Decision | Evidence needed before resolution |
| --- | --- |
| D04-01 · Contract evolution | Specify encoding, schema ownership, representation of artifact data, migration and backward compatibility strategy. Check real adapters for camera conventions and artifact metadata. R-02/05/13 and ADRs 04-01/02. |
| D04-02 · Workers and transactional storage | Evaluate lease/fence semantics, revision conflicts, high-throughput evidence boundaries, cancellation and recoverable staged writes. Confirm against restore drills and CI in the stages that implement them. R-18/19/23 and ADR 04-03. |
| D04-03 · Preview and quality eligibility | Independently agree coherence, coverage, failure and calibration criteria after development trials. Specify first-preview and after-each-image behavior with a documented unknown path. R-06/08/17/24 and ADR 04-03. |
| D04-04 · Physical scale and exports | Decide independent references, depth convention mappings, uncertainty calibration, unit/axis export details and device matrix. Validate AR fallback and scale evidence on actual targets. R-07/10/11/17 and ADRs 04-02/05. |
| D04-05 · Policy and resource strategy | Fit gain definitions, weights and cost/stopping criteria on approved development data. Review model rights, CPU compatibility and accelerator access with reproducible evidence before S16 decisions. R-09/12/13/15/16/19 and ADR 04-06. |
| D04-06 · Access and release boundaries | Define exact identities, role capability enums, tenants, share expiration and revocation, data retention and independent Locked Test custody. Verify least privilege through future authorization tests. R-18/20/21/22 and ADR 04-04. |
| D04-07 · Governance | Carry forward independent human/scientific review, archive custody, acceptance of the independent restore and separate physical/off-host backup. Track obligations under [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146), [CR-002](https://github.com/Ayham823/MenuAR-AI/issues/148) and [CR-003](https://github.com/Ayham823/MenuAR-AI/issues/150). |

All seven verification gates remain governed by WorkStages. Model, runtime and interface candidates from Stage 03 are evidence inputs. The Python example exercises only the synthetic adapter boundary.
