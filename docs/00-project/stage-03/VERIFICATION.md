# Stage 03 verification report

**2026-12-01 · Early Project & Model Research · Prepared for review**

## Authorization and references

[CR-002](https://github.com/Ayham823/MenuAR-AI/issues/148) authorizes Stage 03 under the prior-stage handoff exception. The isolated branch `docs/stage-03-early-research` starts from `a9a07a7b57bc59af0615b6cb6b7a7c6b621af0c4`, the verified `main` merge of [PR #147](https://github.com/Ayham823/MenuAR-AI/pull/147). Stage 01 and 02 remain subject to the human review and archive obligations in CR-002.

| Reference read | SHA-256 and applied sections |
| --- | --- |
| [Master](../references/MenuAR_AI_Master.docx) | `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` · §§03–08 for engines and research, §§09–12 for platform, interfaces and evidence |
| [WorkStages](../references/MenuAR_AI_WorkStages.docx) | `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543` · S03 for outputs and S10–S16 / Gate 01 for later research and selection |
| [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md) | `297b8639f9c3e99b0e14dd6cbcd64958b62763b0106365f1f01c1e05a24fb617` · requirement IDs used in dossiers, plus scope and evidence classifications |

SHA-256 was computed on the isolated checkout using `Get-FileHash -Algorithm SHA256`. The two Word file digests match the registered baseline; the requirements digest identifies the checked version. The [Stage 01 protocol](../stage-01/01.04-EXPERIMENTAL-PROTOCOL.md) supplies comparison constraints. The [Stage 02 environment evidence](../stage-02/VERIFICATION.md) supplies historical hardware and CPU results.

## Deliverables and checks

| Deliverable | Verification |
| --- | --- |
| [Candidate registry](../../01-research/stage-03/CANDIDATE-REGISTRY.md) | 16 methods, components and product references plus five interface technology entries |
| [Model candidates](../../04-models/stage-03/MODEL-CANDIDATES.md) | 11 preliminary dossiers with weight and code rights treated separately |
| [Dataset candidates](../../05-datasets/stage-03/DATASET-CANDIDATES.md) | Four source/fixture dossiers with provenance, purpose and rights |
| [Comparison matrices](../../01-research/stage-03/COMPARISON-MATRICES.md) | Shortlists for E01–E08, FA-MONBV, learned scale, supporting FAAR and three interfaces |
| [Feasibility notes](../../01-research/stage-03/FEASIBILITY.md) | Host evidence and external requirements distinguished from prospective evaluation |
| [Bibliography](../../01-research/stage-03/BIBLIOGRAPHY.md) | 36 matching citation anchors and 113 distinct external source URLs |
| [Open-question register](../../01-research/stage-03/OPEN-QUESTIONS.md) | 12 follow-ups with proposed evidence and checkpoints |
| This report | Input provenance, output coverage, source and scope checks, and acceptance boundary |

Local validation checked each dossier for six evidence fields and valid Stage 01 requirement IDs. The matrices reference valid candidate IDs, all eight engines and all three interfaces. All 68 relative links and anchors resolve in the isolated checkout.

## Source verification

Primary papers or author preprints support descriptions of methods. Maintainer repositories and official documentation support I/O, dependencies and published resource requirements. Code grants, cards, data deposits and service terms are treated separately. Vendor sources establish stated features only. GitHub metadata supplied last-push and archived flags for 29 distinct public repositories. These are activity indicators.

The bounded HTTPS check requested page headers and read at most 512 bytes per response. Of the 113 retained URLs, 107 returned 2xx on the initial pass, including the FoodKit DOI redirect to its figshare landing page. Four license texts were read separately through official GitHub contents endpoints after 503 responses on the browser views. Blender's canonical 4.5 LTS page and Purdue's MetaFood3D page were available as indexed first-party text. Direct access was limited by a 403 for Blender and intermittent timeout or a local certificate-chain error for Purdue. Recheck live dataset terms before acquiring or reusing files. Model gates and linked binaries were not tested. No weights, datasets or model payloads were acquired.

## Scope and review boundary

The shortlist is preliminary. WorkStages schedules a broader model review in S12 and final decisions in S16, followed by Gate 01. Master §10 keeps the commercial Restaurant Platform supporting. Core Research & AI Platform and private Master Control Center obligations, native/web AR and QR per AI level and result are preserved. No architecture was adopted, research metric threshold was set, model was run, trained or selected, or legacy path was changed.

Review rights and feasibility gaps in the question register before further candidate work. Stage 03 awaits independent review. CR-002 leaves earlier formal review, archive custody and independent restore acceptance pending, with separate physical backup still due. This document records no acceptance or start of Stage 04.
