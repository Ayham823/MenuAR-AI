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
| DEV-01 — CI and local workspace checks | PR [#243](https://github.com/Ayham823/MenuAR-AI/pull/243), head `e116826`, [four hosted checks passed](https://github.com/Ayham823/MenuAR-AI/actions/runs/50696253350). The candidate is open. | Record independent review at the tested head, then integrate into main. |
| DEV-02 — Docker runtime and offline recreation | PR [#244](https://github.com/Ayham823/MenuAR-AI/pull/244), head `ef13c63`, [six hosted checks passed](https://github.com/Ayham823/MenuAR-AI/actions/runs/50785396317). Native Windows Docker Desktop built the candidate and recreated the workspace from the same local image without a pull. The database and identity fingerprint matched across the recreation. Twenty-eight focused Windows tests passed. | Retarget after DEV-01 lands, review the resulting diff and rerun exact-head checks. Preserve the disposable Windows evidence. |
| DEV-03 and subsequent work | Pending DEV-01 and DEV-02 integration and reconciliation with the original plan. | Confirm the original scope and acceptance conditions before changing the queue or declaring a new phase. |

## Data consolidation

The Windows migration receipt matches each copied payload by SHA-256. Keep
recovered run files and verified snapshots together under
`.local/menuar-data/recovered/wsl-recovery-391` (relative to a default local
checkout). This is a recovery archive. Native SQLite workspaces keep their own
active data and identities. Select and validate assets before importing them
into an active view or offering them for exchange. See
[Where things live](WHERE_THINGS_LIVE.md) and the
[engineering runbook](../00-project/cr-017/DEVELOPMENT.md).
