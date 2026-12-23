# MenuAR AI — main engineering plan (DevOps and DataOps)

The one engineering plan. It says what each stage DEV-00 to DEV-13 must deliver, what it depends
on, and where it really stands. Tasks and their order live only in the
[execution queue](../../NEXT_WORK.md#execution-queue). Owner decisions live in
[Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189). The research plan of 35
stages is separate and unchanged: the project stays in Stage 14.

## الخلاصة بالعربية

- هذه هي الخطة الهندسية الوحيدة. قائمة التنفيذ الوحيدة هي `NEXT_WORK.md`.
- اكتمل DEV-00 وDEV-01 وDEV-02 وDEV-03. بُنيت أدوات DEV-04 إلى DEV-09 واختُبرت، وأول رفع فعلي إلى Drive ينتظر استئناف المزامنة على حاسوب المالك.
- DEV-10 موثّقة دون تطوير إضافي، وDEV-12 مؤجلة، وDEV-13 تحتاج حاسوبًا ثانيًا فعليًا.
- لا تحذف أي خطوة ملفًا قديمًا، ولا تغيّر معرّف تجربة، ولا تبدأ مرحلة علمية جديدة.

## Fixed rules

- GitHub holds code and documents. Docker holds the shared runtime. Private Google Drive holds
  approved data. Each computer has its own SQLite database, which is never synchronized.
- No permanent server, paid service or Kubernetes.
- Keep every AI level, original photo, result and failure, with its original ID.
- No destructive cleanup or data migration without the owner's approval.
- A pull request merges after exact-head CI, review and owner approval.

## Stages

| Stage | Depends on | Accepted when | State on 2026-12-23 |
| --- | --- | --- | --- |
| DEV-00 Audit and planning | — | Inventory of Windows, WSL, GitHub, Docker and Drive is recorded | **Done.** Evidence kept |
| DEV-01 CI/CD and dependencies | 00 | Locked installs; all required checks run on the exact commit | **Done** in #243. One dated security exception, see below |
| DEV-02 Docker and runtime | 01 | Workspace and engines start from pinned images, also offline | **Done** in #244 |
| DEV-03 Data architecture and SQLite | 02 | Independent catalog; every local data folder has a recorded rights decision; gaps documented | **Done** with this change; [closing record](#dev-03-closing-record) |
| DEV-04 DVC and Google Drive | 03 | Versions with SHA-256, incremental transfer, readback, and a restore from Drive | **Built and tested.** Five collections saved. Upload to Drive not confirmed: syncing is paused on the owner's computer |
| DEV-05 AI evolution registry | 03 | Every level, including those on unmerged branches, is listed with its full ID and exact commit | **Built and tested.** 14 ledger levels, 5 branch levels and 2 reports are listed; all commits verified |
| DEV-06 Experiment and artifact registry | 04, 05 | One view of levels, trials, files and versions, built from the existing records | **Built and tested.** `scripts.registry list`; the catalog covers single files |
| DEV-07 Multi-computer sync | 04 | Two copies exchange versions; conflicts stop and keep both sides; no live SQLite | **Built and tested on one computer.** Sync into an empty data folder and conflicts work there; the second computer is DEV-13 |
| DEV-08 Historical reproducibility | 05 | Each recorded commit can be fetched and its saved results checked | **Built and tested.** L01 to L04 rebuilt from their own commits with 14 of 14 saved values equal. The full Git history is a data version |
| DEV-09 Startup and developer CLI | 04 | `start.ps1` starts Windows and Docker, and offers status, doctor and sync | **Built and tested on Windows.** Docker is covered by status; startup was accepted in DEV-02 |
| DEV-10 Backup and recovery | 03 | Existing backup and restore paths are documented and tested | **Documented**, see [below](#dev-10-backup-and-recovery). No further development now |
| DEV-11 Observability, performance, security | 02 | Project Control shows health, performance, errors and security | **Merged** in #249. Playground trials now also record CPU time and peak memory |
| DEV-12 Distributed computing | real need | — | **Deferred** until one computer is not enough |
| DEV-13 Two-computer acceptance | 04, 07, 09 | A second physical computer clones, restores, runs, syncs and recovers from the documents alone | **Waiting** for a second computer (queue item Q4) |

A stage that waits for something does not hold back stages that do not depend on it.

## The 24 areas

The owner's request refers to 24 areas. No earlier list was found in the repository, the project
files or the saved agent sessions, so this list was derived from the work itself. Replace it here
if an original list turns up.

| # | Area | Stage | Main place |
| --- | --- | --- | --- |
| 1 | Audit and inventory | DEV-00 | [Where things live](WHERE_THINGS_LIVE.md) |
| 2 | Planning and one work queue | DEV-00 | [NEXT_WORK](../../NEXT_WORK.md) |
| 3 | Source control and review | DEV-01 | [CONTRIBUTING](../../CONTRIBUTING.md) |
| 4 | Continuous integration | DEV-01 | [foundation.yml](../../.github/workflows/foundation.yml) |
| 5 | Locked dependencies | DEV-01 | `uv.lock`, `frontend/package-lock.json` |
| 6 | Container images | DEV-02 | [engines](../../scripts/engines.py.md) |
| 7 | Runtime and offline use | DEV-02 | [container bridge](../../scripts/container_bridge.py.md) |
| 8 | Data architecture | DEV-03 | [data catalog](../../scripts/data_catalog.py.md) |
| 9 | Independent SQLite databases | DEV-03 | [development runbook](../00-project/cr-017/DEVELOPMENT.md) |
| 10 | Rights and custody of data | DEV-03 | [`configs/data-versions.json`](../../configs/data-versions.json) |
| 11 | Data versions | DEV-04 | [data versions](../../scripts/data_versions.py.md) |
| 12 | Drive storage and integrity | DEV-04 | [`configs/drive-deliveries.json`](../../configs/drive-deliveries.json) |
| 13 | AI level history | DEV-05 | [levels](../../scripts/levels.py.md) |
| 14 | Experiment records | DEV-06 | [registry](../../scripts/registry.py.md) |
| 15 | Artifact records | DEV-06 | [data catalog](../../scripts/data_catalog.py.md) |
| 16 | Sync between computers | DEV-07 | [status, doctor, sync](../../scripts/workspace.py.md) |
| 17 | Conflict handling | DEV-07 | [data versions](../../scripts/data_versions.py.md#two-computers) |
| 18 | Reproducing old versions | DEV-08 | [registry](../../scripts/registry.py.md#getting-an-old-version-back) |
| 19 | One start command and CLI | DEV-09 | [start.ps1](../../start.ps1.md) |
| 20 | Backup, recovery and retention | DEV-10 | [recovery](../00-project/cr-017/RECOVERY.md) |
| 21 | Observability and performance | DEV-11 | [DEV-11](DEV-11-OBSERVABILITY.md) |
| 22 | Local and supply-chain security | DEV-11, DEV-01 | [CI and security](../11-testing/stage-08/CI-AND-SECURITY.md) |
| 23 | Distributed computing | DEV-12 | Deferred |
| 24 | Independent acceptance | DEV-13 | [second computer](SECOND_COMPUTER_SETUP.md) |

## Security exception

`osv-scanner.toml` ignores one advisory, GHSA-rr9w-vmjp-9cg9 in Pillow 13.0.0, until 22 January
2027. The owner approved it on 23 December 2026. No fixed release exists, and the fault needs
`ImageMath`, which this project does not call. Every other advisory still fails the check. When
the date passes the check fails again: upgrade Pillow, or ask the owner for a new decision.

## DEV-03 closing record

Closed on 2026-12-23 under the owner's instruction to finish the closing conditions, document the
gaps and not let less critical tasks hold back independent work.

| Condition | Result |
| --- | --- |
| #246, #247 and #248 merged after CI | Met |
| Rebuilt catalog has no blocked item | Met: 1,185 files, 8 sound databases, 391 of 391 recovered files verified, 0 blocked |
| Pinned deliveries match a fresh restore | Met for all three on the owner's computer |
| Unclear rights and custody have a decision | Met: each data folder is listed in `configs/data-versions.json`. Unclear material is `local-only`, and the tools refuse to share it |
| Restore on a second computer | Moved to DEV-13 (Q4). Not done, and not claimed |

Known gaps. All related files stay in place:

| Gap | Decision |
| --- | --- |
| 167 references without a located file, and 54 known from metadata only | Kept as unresolved in the catalog. Not evidence of data loss |
| 94 mask digests without a file | Kept as unresolved |
| 846 Drive files with no local match | Stay on Drive. Compare when a task needs them |
| 1,130 indexed files without a declared licence | Not cleared for publication, training or evidence. The recovered WSL copy stays on its computer |
| Missing manifest of the first Commons cohort | Stays missing. Do not substitute another |
| Drive folder `2026-12-18-Claude-results` (five files) without pinned digests | Pin it after its bytes are read back and checked |

## DEV-10 backup and recovery

| What | How it is protected | How to restore |
| --- | --- | --- |
| Code and history | GitHub, each clone, and the `git-history` collection | `git clone` |
| Approved deliveries | Drive, pinned by SHA-256 | `python -m scripts.sync_data` |
| Versioned collections | Private DVC store | `python -m scripts.data_versions restore NAME` |
| Playground trials | Automatic copy after each trial | [playground backup](../../scripts/playground_backup.py.md) |
| Workspace database | `backend.backup`, separate for each computer | [recovery](../00-project/cr-017/RECOVERY.md) |
| Old packages | Never deleted. `scripts.retention` only suggests | Owner decision |

A copy on the same disk does not protect against losing the disk.

## Earlier records

<details>
<summary>DEV-03 working record, kept as written. The plan above replaces its next steps.</summary>

### DEV-03 record of 21–23 December 2026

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

#### Verification record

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

#### Local trial recovery checkpoint

Each completed Playground batch records immutable inputs, revision IDs, environment versions, elapsed time, engine options and failure or artifact evidence. Verify a private snapshot in a fresh directory before team transfer. Q4 requires a second physical device. DEV-04 remains gated on the recorded prerequisites above.

#### Remaining DevOps work at that time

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

</details>
