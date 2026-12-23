# Engineering & Research Platform DevOps Master Plan V1.0

Working project record compiled from the owner’s instructions, the current
project governance, the DevOps pull requests, and the Windows audit. The
original standalone plan must be reconciled with this record when it is
available. [NEXT_WORK](../../NEXT_WORK.md) is the execution queue.
[Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) records
owner decisions. The research scope stays within Stage 14 and the approved
research roadmap and identifiers.

## Operating model

- Develop and test locally on Windows first. Use Docker Linux containers for
  the shared runtime. WSL remains an optional environment.
- Use GitHub for source, review, and documentation. Do not commit local data,
  databases, restricted weights, credentials, or private evidence to the public
  repository. Work on a branch and submit a pull request.
- Keep each of the three team members’ SQLite stores independent. Exchange
  approved immutable, versioned data packages with a checksum inventory.
  Keep delivery custody in the authorized private Drive destination.
- Preserve experiment IDs, levels, provenance, failures, and teammate
  contributions. Work within the current stage and recorded release approvals.
- No paid services or permanent server are required by this plan.

## Execution and verification

| Work | Verified status | Acceptance before completion |
| --- | --- | --- |
| DEV-00 — audit and planning | Audit compared Windows, WSL, GitHub, Docker, and Drive. A file-by-file WSL inventory and archive comparison were recorded. | Keep source copies and inventory evidence. Note differences and custody explicitly. |
| DEV-01 | Merged #243 at `02fa245` after four checks. | Owner waived independent review for #243 and #244 only. |
| DEV-02 | Merged #244 at `b7ac26d` after [six checks](https://github.com/Ayham823/MenuAR-AI/actions/runs/50833264773). Windows Docker Desktop offline recreation preserved the runtime fingerprint. | Keep the device evidence private. |
| DEV-03 — Data Architecture & SQLite Infrastructure | Catalog v2 and recovery checks in #246. Evidence gaps remain open. | See [data catalog](../../scripts/data_catalog.py.md). Owner approved merge and explicitly waived independent review for #246 only. CI remains required. |
| DEV-04 | Future versioning, incremental exchange, DVC, private Drive and content-addressed storage. | No synchronization or automatic promotion in DEV-03. |

## Data consolidation

The Windows migration receipt matches each copied payload by SHA-256. Keep
recovered run files and verified snapshots together under
`.local/menuar-data/recovered/wsl-recovery-391` (relative to a default local
checkout). This is a recovery archive. Native SQLite workspaces keep their own
active data and identities. Select and validate assets before importing them
into an active view or offering them for exchange. See
[Where things live](WHERE_THINGS_LIVE.md) and the
[engineering runbook](../00-project/cr-017/DEVELOPMENT.md).

## DEV-03 closeout and outstanding decisions

[PR #246](https://github.com/Ayham823/MenuAR-AI/pull/246) adds private catalog
v2 and report checks. Recovery covered 391 paths and eight closed SQLite
snapshots. Rebuild and readback are independent of live stores. The local
reconciliation records role evidence, duplicate membership, external hash
coverage and missing inputs. Keep the per-file audit private.

- Review reported data separately from repeatable experiments. The main
  ledger still has 14 entries. Keep alternative L15 and L16 IDs and the L17
  candidate on their own branches until a reviewed integration decision.
- Never count an aggregate digest as a missing photo. Preserve unresolved
  sources, licensing questions, negative outcomes and package-only results.
- [FoodKit source receipts](../05-datasets/stage-13/SOURCE-RECEIPTS.md)
  concern the publisher deposit. The local subset remains subject to
  [selection review](../05-datasets/stage-14/FOODKIT-PILOT-SELECTION.json).
  [NU FOOD](https://www.cs.is.i.nagoya-u.ac.jp/opensource/nufood/) is CC BY-SA
  4.0 and [Nutrition5k](https://github.com/google-research-datasets/Nutrition5k)
  is CC BY 4.0. Check exact files, attribution and permitted operations.
  The [TripoSR notice](https://github.com/VAST-AI-Research/TripoSR) does not
  establish provenance of each example or authorize weight use here.
- The owner approved integration and explicitly waived independent review
  for #246 alone. Future changes retain normal review requirements.
- Keep DEV-04 on hold. A second-device restore receipt and disposition of
  unverified custody and rights remain outstanding.

### Verification record

The Windows rebuild retained the data IDs, paths, sizes and hashes of 1,067
index entries. All 391 recovered files matched. Both rebuilds agreed. All
eight closed recovery databases passed integrity and foreign key checks.
Catalog v2 groups duplicate occurrences without removing any source.

The original 228 unresolved references were traced to their producing
records. Four matched Git blobs and four were reproduced as metadata.
The initial review left 220 references without exact evidence. The later
private reconciliation still has 167 unlocated references, 54 metadata-only
references, four Git blobs, two archive members and one publisher match
across the original set of 228.
Expanded dictionary traversal also identified 94 mask digests needing
follow-up. All 87 historical images now have layout-based roles. A role
does not imply a known creator, license, or research experiment.
The 846 previously unmatched Drive entries still lack exact local matches
within the audited roots. A missing hash match does not imply data loss.
Keep per-file evidence private. No direct database sync or blanket import.

### Local trial recovery checkpoint

Each completed Playground batch records immutable inputs, revision IDs, environment versions, elapsed time, engine options and failure or artifact evidence. Verify a private snapshot in a fresh directory before team transfer. Q4 requires a second physical device. DEV-04 remains gated on the recorded prerequisites above.

### Remaining DevOps work

- [#247](https://github.com/Ayham823/MenuAR-AI/pull/247) precedes
  [#248](https://github.com/Ayham823/MenuAR-AI/pull/248). Both require green
  security CI and independent review. The audit reports
  [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
  on Pillow 13.0.0. Wait for a supported fix or validate a replacement before
  merging. Keep the dependency audit enabled and check all affected locks.
- Windows and Docker launch from `start.ps1`. Docker keeps its local SQLite
  volume and presents saved trials from the host data mount read-only.
  Native Windows retains the existing generation and phone sharing paths.
- Keep the private reconciliation receipts with their data. Seventeen
  additional WSL hash matches fall outside the original 228 references and
  94 additional mask references. The 846 Drive-only entries remain a
  coverage gap. Review licenses and custody before redistribution or
  research use. A same-host recovery is separate from the second-device
  acceptance check.
- Keep DEV-03 open until the review, CI and acceptance checks are recorded.
  DEV-04 can then begin with versioned file exchange in private team
  storage. Runtime SQLite remains local on each device.

The local DevOps verification passed 40 targeted Python tests. A separate
Docker workspace passed two launches with networking disabled and a read-only
root and host delivery mount. Both launches served the two existing Burger
Profile previews and their original inputs. The second launch read the SQLite
checkpoint left by the first in the test volume. This verifies same-host
container recreation only.
