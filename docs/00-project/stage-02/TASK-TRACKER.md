# MenuAR AI Stage 02 Task Tracker

The owner ratified a limited Stage 02 entry exception under [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146#issuecomment-7293896090). It permits preservation work and the isolated foundation while deferring formal Stage 01 human acceptance. Archive custody, independent human restore acceptance and final Stage 02 acceptance retain their own evidence requirements.

| Task | Output and evidence | Proposed accountability | Status |
| --- | --- | --- | --- |
| 02.01 Entry and change record | PRs #144 and #145, verified main and Word hashes, and scope of the CR-001 exception. | Project owner for authorization, independent human review pending | Limited technical entry verified |
| 02.02 Inventory and capacity | Full legacy tree and linked Git state, Windows and WSL free space and asset categories. | Stage 02 technical work | Measured |
| 02.03 Backup and restore | Restricted archive, checksums and isolated restore test, with worktree state, restored asset and Git integrity evidence. | Technical operator, proposed project-owner custody, independent human witness pending | Archive, filesystem restore, all 14 native fresh-index pairs and native Git integrity verified. Witnessed acceptance pending. |
| 02.04 Greenfield repository | Separate checkout from verified main. Preserve all 13 Stage 01 files, reserve WorkStages directories and establish contribution and storage conventions. | Platform role, named review pending | Ancestry, all 13 Stage 01 blobs and scoped diff verified. |
| 02.05 Reproducible environment | Python 3.12 and pinned uv/PyTorch CPU lock, development and test profiles, future training separation and hardware inventory. | Platform role, named review pending | Windows and WSL development and WSL test-only syncs passed. See [environment](ENVIRONMENT.md). |
| 02.06 Smoke and CI checks | Ruff configuration, deterministic CPU smoke tests and Windows/Ubuntu GitHub Actions. | Platform role, named review pending | Local and hosted checks passed after the workflow correction. See [verification](VERIFICATION.md). |
| 02.07 Verification and exit | Evidence, limitations, archive custody and independent dispositions, and exact registered revision when accepted. | Independent reviewers and project owner | Technical verification passed. Stage 02 remains open for human acceptance. |

## Decision record

- **CR-001 scope** Owner approval and AI-assisted technical review support this operational entry. Formal Stage 01 acceptance and the seven project gates retain their independent review requirements.
- **Foundation target** Python 3.12 on x86-64 Windows and Linux/WSL with the pinned CPU index. This establishes development and testing behavior. Accelerator, training, model and architecture choices remain with their later review stages.
- **Preservation boundary** The archival payload and private manifests stay outside Git. The original legacy checkout and assets remain in place. Final archival acceptance requires recorded custody and an independent human witness.
- **Physical backup** The current archive and Ubuntu VHD share disk 0. A verified copy on an approved separate device or off-host location remains a disaster-recovery recommendation.

[Stage 02 verification](VERIFICATION.md) records observations and limitations. Stage 03 remains outside this work.
