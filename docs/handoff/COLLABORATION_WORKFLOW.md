# Team collaboration workflow

> **Development paused — organization only.** First read [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) and obey its live owner decision. No new task claims, implementation, capture, model execution, training, releases, merges or stage advancement until explicit owner resumption. Historical instructions below apply only after resumption and applicable approvals. Preserve existing work and report its state; do not discard it.

Mandatory rules: [AGENTS](../../AGENTS.md), [CONTRIBUTING](../../CONTRIBUTING.md), [CR-017 governance](../00-project/cr-017/GOVERNANCE.md), [multi-device](../00-project/cr-017/MULTI-DEVICE.md), [team responsibilities](../00-project/stage-01/01.05-TEAM-RESPONSIBILITIES.md).

## Shared task tracking
Use GitHub Issues as the central task register, with PRs linked to those Issues. Use an existing scoped issue/comment if suitable; do not open duplicate Issues. Each task records: stage/task ID, requirement, current baseline SHA, scope/authorization, dependencies, accountable GitHub user, independent reviewer, state, branch, PR, evidence/limitations and latest update. Owner confirms assignment before implementation. Existing claims and progress reports are not automatically authorization for a new operation.

Suggested states: Backlog → Ready → In progress → In review → Approved → Done; Blocked or Deferred when appropriate. Ready requires prerequisites and scope; Done requires accepted merge or reviewed non-code evidence. GitHub labels/projects can be added later after verifying access; this document does not claim a Project board or automated enforcement exists.

Before EVERY session/task/resume: refresh main, branches, Issues/comments, PRs, Actions, owner decisions and other contributors' work. Confirm no overlap. If a teammate owns related work, coordinate reuse or review rather than duplicating it. One writer per task branch. On handoff, stop writing and share reviewed head/receipt, then next writer independently fetches. If access is unavailable, hold overlapping implementation.

## Review and completion
Submit focused PR with linked task, changed scope, exact head, test commands/results, security and resource evidence where applicable, known limitations and rollback. Review the actual code and exact candidate. Independent review, relevant CI, owner approval and applicable acceptance before merging. No force pushes, direct main writes, self-approval or automatic bulk merges. Record new head and disposition. Update PROJECT_STATUS/NEXT_WORK when accepted status changes; use Issues/PRs for ordinary progress.

Maintain local custody; no shared writable SQLite, credentials, private quarantine, held views or restricted weights. Approved synthetic exchange only per [EXCHANGE](../00-project/cr-017/EXCHANGE.md). Separate scientific/rights/custody and human review requirements remain.
