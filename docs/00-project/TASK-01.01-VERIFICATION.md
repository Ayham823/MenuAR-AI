# MenuAR AI Task 01.01 Verification Report

- **Review date** 2026-11-30
- **Proposed baseline** `SCOPE-2026-11-30-v1.0`
- **Disposition** Draft registration for independent team review. Keep Task 01.01 open pending verified registration on `main` and recorded team acceptance.

Both Word references match their recorded SHA-256 values and govern future execution as described in the revised scope. The registration branch starts at verified GitHub `main` in an isolated checkout. The prior WSL inspection found a clean active working tree and unstaged changes in all 13 linked worktrees. The live remote now contains the commit flagged by the earlier cached-ref comparison. The linked edits and off-Git assets remain preservation risks.

## Reference validation

| Supplied file | Role and validation | Computed SHA-256 |
| --- | --- | --- |
| [MenuAR_AI_Master.docx](references/MenuAR_AI_Master.docx) | Passed. Vision, functional scope, research and delivery requirements. The matching row in the scope draft uses the filename `MenuAR_AI_Master(1).docx`. | `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` |
| [MenuAR_AI_WorkStages.docx](references/MenuAR_AI_WorkStages.docx) | Passed. Execution order, deliverables, evidence and gates. The filename and digest match the scope draft. | `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543` |
| Supplied `PROJECT_SCOPE.md` | Readable UTF-8 source draft. Both expected Word digests in §1 match independently computed values. | `4b13147019ab3784b9bee20ba61cdb24fcb45b7f19799299632017808877a0c8` |
| Prepared scope revision | Task 01.01 scope corrections before the baseline authority and draft registration wording were added. | `b3119ce441584ec319713755fcf49f80a373df21eed460f25fc260b7e52993de` |
| [Registration scope draft](PROJECT_SCOPE.md) | Identifies the new Master and WorkStages as the governing references for future work and records the review status. | `a9cb5ef6db58259441b1d7d0c9f4a414c1d5005c814d45a19d022f7da3172073` |

The numbered Master filename was absent from the supplied directory. The digest match establishes that the supplied file has the bytes recorded for the numbered reference. The package retains the supplied filename and records both names here.

PowerShell `Get-FileHash -Algorithm SHA256` verified the supplied files and reference copies. Both DOCX packages passed ZIP integrity and XML parsing checks. The content review covered document text and tables in order, plus supplemental text parts.

## Corrected scope findings

The Master defines eight functional engines, the website and control center, and the associated research, data, evaluation and operations requirements. WorkStages defines how those responsibilities are delivered in 35 stages. The scope draft preserves the core, supporting, study and future classifications. T4 and T5 are core training, T6–T8 are supporting, and T1–T3 are study tracks. The associated capture, image quality and spatial capabilities remain core. Traceability runs through Master §§02–07 and §§09–13, the WorkStages execution rules, and scope draft §§2–5.

The reference sequence keeps architecture provisional through early development, tests candidate components before Stage 16 selection, and requires seven gates after Stages 16, 20, 23, 29, 33, 34 and 35. Both sources require independent reference measurements, dish-level separation, fair policy comparisons, and a frozen protocol before opening the locked test. They distinguish operational acceptance from evidence of research superiority and call for recording negative results. See Master §§05–08, WorkStages Stages 13–16, 24 and 34 and its verification gates, and scope draft §§4 and 6.

| Finding | Correction and remaining decision |
| --- | --- |
| **Stage 16 selection and Gate 01** | Revised scope §§5–6 place final model and component selection and architecture decisions during Stage 16, informed by Stage 15 benchmarking. Gate 01 reviews the decision and evidence after Stage 16. WorkStages applies these selections in Stage 17. |
| **FA-MONBV objectives** | Revised scope §4 uses the Master §04 score of five gain objectives for geometry, scale, texture, coverage and semantics, with one subtractive capture-cost objective. This resolves the scope interpretation of the “six gains” shorthand in Master §07 and WorkStages Stage 25. The research protocol still needs to specify cost measurement, labels and weights. |
| **Initial multi-view reconstruction** | Revised scope §2 calls for accepted, mutually consistent views that provide enough evidence for a valid first reconstruction. It defines the capture state before the first preview and requires updates and evaluation after each subsequent accepted image. The separate final reconstruction follows evidence sufficiency. First-preview criteria remain for requirements and feasibility review. Master §§02–03 and WorkStages Stages 20–21 establish the multi-view and incremental requirements. |
| **Per-image evidence and recovery** | Revised scope §3 explicitly preserves the complete Master §12 capture record and the WorkStages per-image evidence rule, including original and processed images, masks, camera pose/angle/depth/calibration, before/after state, dimensions and scale sources, confidence, quality/coverage/textures, missing and inferred regions, decision and reason, time and memory, versions, settings and experiment ID. It records improvement, regression and failure and explains unavailable fields during initial capture or rejection. It also retains the Master §09 requirements for session/checkpoint recovery and P50/P95 update performance and resource measurement. |
| **AR platforms and QR coverage** | Revised scope §3 names the interactive Web 3D viewer, iOS Quick Look/USDZ, Android Scene Viewer, WebXR, true-scale placement, stability and drift checks, and 3D fallback. It requires per-level generation and a QR code per AI level and result as in Master §§03 and 10, plus result/version association in WorkStages Stage 33. Target devices, browsers and QR mapping details remain for requirements review. |
| **Research and system acceptance** | Master §§04, 06 and 08 and WorkStages Stages 13, 29 and 34 require independently verified references, distinct system and research criteria, and freezing the protocol before locked testing. Primary endpoint, effect size, sample size, reference error and numerical thresholds remain open. The comparison protocol must cover quality at equal image budgets and images/time to reach target quality. A budget-limited result with insufficient evidence is incomplete. |

The Task 01.01 label and baseline ID are proposed planning conventions. The existing GitHub workflow uses G0–G6 source task IDs. Agree the mapping during registration and retain both identifiers where applicable.

The new Master governs future requirements and scope. The new WorkStages governs future execution order, deliverables, verification and gates. Retain legacy references and evidence for traceability and document conflicts through baseline change control.

## Repository status

The original Windows task workspace is outside Git. A read-only WSL Ubuntu inspection used `realpath` and `git rev-parse` to confirm the existing checkout. The table records that preservation snapshot from 2026-11-30. Live GitHub refs were verified separately for registration.

| Item | Verified value |
| --- | --- |
| Repository root | `/home/win11/MenuAR-AI` in WSL Ubuntu |
| Git directory | `/home/win11/MenuAR-AI/.git` |
| Configured remote | `origin` uses `https://github.com/Ayham823/MenuAR-AI.git` for fetch and push. |
| Current branch and HEAD | `feat/dish-review-ownership` at `fcc9c6e5285c90015afcdd9a4679e0a1014affe6`, “Merge English documentation from feat/mock-upload-pipeline.” |
| Current checkout | Clean. Zero staged, unstaged, conflicted or non-ignored untracked paths. Both staged and unstaged name-status diffs were empty. |
| Cached upstream comparison | At inspection, the branch was 0 ahead and 0 behind local `origin/feat/dish-review-ownership` and 13 commits ahead of local `origin/main`. |
| Other Git state | Fifteen local branches and fourteen registered worktrees including the active checkout. Zero stashes and no Git submodule entries in the current checkout's index. |
| Proposed registration directory | `docs/00-project/` is absent on disk in the active checkout and absent from the trees for `HEAD`, `main` and cached `origin/main`. The active checkout has existing `docs/project/` and `docs/references/`. |

Read-only inspection used Git with optional locks and the file-system monitor disabled. Evidence came from `remote -v`, `rev-parse`, `status --porcelain=v2 --branch --untracked-files=all --ignore-submodules=none`, staged and unstaged `diff --name-status`, `worktree list --porcelain`, `for-each-ref`, `rev-list`, `ls-files` and `ls-tree`. The WSL checkout and its refs were left in place.

## Existing work and preservation risks

| Inventory | Verified evidence and preservation impact |
| --- | --- |
| Tracked project assets | The active checkout includes API and AI scaffold code, tests, CI, planning documents, decisions and prior validation records, plus two small PNG fixtures and a manifest in `data/examples/manifest_v0_1/`. Its `docs/references/` contains an older Hebrew Master DOCX and text references. Preserve the existing materials and identify the revised baseline by its own paths and hashes. |
| Dirty linked worktrees | All 13 are beneath the ignored `.local/` directory. Twelve each have one unstaged modification to `tests/unit/test_smoke_test.py`. `.local/measured-plate-scale` has 19 unstaged files across the backend, tests, AR documentation and Quick Look export tooling. All linked worktrees reported zero staged, conflicted and non-ignored untracked files. The 31 changed path instances are outside the active checkout's clean status. |
| Branch provenance | `feat/unified-upload-preview` has no configured upstream. Its tip, `e61967e1d67dc9adab4d2bce9b71bfc4c8f627f5`, was absent from the WSL checkout's cached remote refs. The live GitHub ref `refs/heads/feat/unified-upload-preview` now points to that same commit. `feat/measured-plate-scale` also has no configured upstream and shares its committed tip with `feat/generated-quick-look` in the WSL snapshot. Preserve both local branch names and their working-tree changes. |
| Ignored assets | Ignored paths include `.local/`, local virtual environments and caches. The asset inventory confirmed `.local/segmentation-weights/u2netp.onnx` (4,574,861 bytes), candidate checkpoint files and experiment records under `.local/phase15-decoder-run-v1/`, and images, databases and mesh/AR files across `.local/commons-matched-*`, `.local/phone-upload-preview-data/` and other experiment folders. `.local/phase11/` alone contains about 2.96 GB of files. The inventory used path, file type and size. Data rights, contents and backup coverage remain unverified. |

A remote clone omits unstaged edits and ignored assets. Preserve `.local/` because it contains registered worktrees as well as data and experiment artifacts. Prior experiments remain historical material until evaluated against the applicable current-scope criteria. Registration uses an independent clone and leaves the existing WSL checkout, its worktrees and its ignored assets in place.

## Registration location

The registration branch uses `docs/00-project/`, the location named in the WorkStages project tree.

```text
docs/00-project/
  PROJECT_SCOPE.md
  TASK-01.01-VERIFICATION.md
  references/
    MenuAR_AI_Master.docx
    MenuAR_AI_WorkStages.docx
```

The two Word originals are byte-identical copies of the supplied files. The two Markdown documents record the scope, provenance, authority, unresolved requirements and preservation inventory. Registration on `main` and independent acceptance remain pending.

## Live registration checks

| Check | Evidence |
| --- | --- |
| Live default branch and base | On 2026-11-30, `git ls-remote --symref` against [Ayham823/MenuAR-AI](https://github.com/Ayham823/MenuAR-AI) returned `HEAD` pointing to `refs/heads/main` at `43e57e2d7c00a2d82885531c720efd5fbe1813ea`. |
| Documentation branch and clean checkout | `refs/heads/docs/stage-01-baseline` was absent in the preflight query. A separate top-level clone matched the live base and was clean when the branch was created. The base tree had no `docs/00-project/` entries. |
| Review boundary | The registration change consists of the four files above. Submit the branch to `main` as a draft PR for independent review. Keep existing branches, PRs, issues and historical references in place. |

## Outstanding decisions and completion recommendation

| For Task 01.01 closure | Evidence needed |
| --- | --- |
| Verify registration on `main`. | Draft PR and commit, followed by confirmation of the registered files on `main` after team review. |
| Resolve task mapping and preservation follow-up. | Map Task 01.01 to the applicable existing G0–G6 record and confirm owners and backup coverage for legacy work and off-Git assets. |
| Assign the task owner and independent reviewer. | Recorded peer acceptance or required revisions, including which open requirements are carried forward to 01.02 or to later feasibility work. WorkStages' Definition of Done calls for ownership, review and evidence. |

The primary metric and quantitative thresholds, reference measurement protocol and dataset licensing, hardware and budget, model selection, target-device matrix, and schedule remain planning decisions. Record their owners and decision points during review. WorkStages assigns model and architecture decisions to Stage 16. Freeze evaluation choices before locked testing.

**Recommendation:** Keep Task 01.01 open until independent acceptance is recorded and baseline registration on `main` is verified.
