# MenuAR AI — mandatory agent and contributor workflow

> **Continuous development within approved scope.** [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority for decisions and approvals; [NEXT_WORK](NEXT_WORK.md) holds the single execution queue. No data acquisition, weight use, real capture release, training, Locked Test, publication or stage transition without the applicable recorded release. Exact-head CI and owner approval precede merge.

Applies to all students, ChatGPT sessions, Codex agents and other contributors. Start with [START_HERE](docs/handoff/START_HERE.md), [PROJECT_STATUS](PROJECT_STATUS.md), [NEXT_WORK](NEXT_WORK.md), [CONTRIBUTING](CONTRIBUTING.md) and [collaboration workflow](docs/handoff/COLLABORATION_WORKFLOW.md).

## Stable version

The last stable version is [`v0.1.0`](docs/handoff/VIEWER_AND_RELEASES.md#releases) of 24 December 2026. The owner resumed development on 25 December 2026 under [CR-019](docs/00-project/CR-019-PARALLEL-FRAMEWORK.md): eight tracks side by side, and gates hold back acceptance, not development. New work starts from current `origin/main` at [where to resume](NEXT_WORK.md#where-to-resume).

- **Level:** one new file, `evaluation/levels/L<number>.json`, made with [`scripts.levels`](scripts/levels.py.md#add-a-level). Never edit a saved level or reuse a number.
- **Engine version:** one new file in `configs/engines`, made with [`backend.engine_catalog`](backend/engine_catalog.py.md). Pages read it from there. Never repeat its texts in page code or change a published version.
- **Private data:** a collection in `configs/data-versions.json`, saved with [`scripts.data_versions`](scripts/data_versions.py.md). Never in Git.
- **Branches:** keep those that `python -m scripts.registry verify` marks `branch only`. Engine versions start from them.

## Continue work / أكمل العمل

When the owner says "continue" or «أكمل العمل» on any authorized computer, in Claude Code, Codex or another agent, do this without relying on any conversation memory:

1. **Report state.** From the repository root run `uv run --locked --no-sync python -m scripts.resume` (add `--json` for machine output). It fetches origin, shows the checkout, uncommitted work, worktrees, open PRs with CI, main CI, the [execution queue](NEXT_WORK.md#execution-queue), existing claims and the next unclaimed Ready task. Read [#189](https://github.com/Ayham823/MenuAR-AI/issues/189) for newer owner decisions. If GitHub is unreachable or the tree has uncommitted work, preserve it and do not start overlapping work.
2. **Restore evidence when the task needs it.** Download the approved delivery from the private Drive folder pinned in [`configs/drive-deliveries.json`](configs/drive-deliveries.json) into a new local folder (manually, or with a Drive connector if the agent has one), then run `python -m scripts.resume --drive-dir <folder>`; add `--restore-into <new empty folder>` for a full restore. It checks every pinned hash before `scripts.drive_handoff` verifies the archive. Never restore over an existing store.
3. **Claim and build.** Take the next task (or the one the owner names), create `<agent>/q<N>-<topic>` from current `origin/main`, and open a draft PR titled `[Q<N>] ...` early so other agents see the claim. One writer per task. Do not assign computers or agents to fixed areas; the claim is the only coordination.
4. **Test and save.** Run the checks in [Verification](#verification) (`scripts.resume --checks` runs lint, format and unit tests). Record commands, exact SHA, inputs, digests, metrics, failures and limitations in the PR. Register results through the existing evidence registry and catalog so earlier levels stay viewable, reproducible and comparable. Heavy approved evidence goes to Drive as a new immutable delivery with a new pin entry; never edit an existing pin.
5. **Hand off.** In the same PR, update the queue row state and evidence, and [PROJECT_STATUS](PROJECT_STATUS.md) if accepted state changed. Post a short result on #189. Mark the PR ready when CI passes; merge only with owner approval. Then run `scripts.resume` again and continue with the next task.

## Before every new or resumed task
1. Fetch the actual repository state. Inspect current main SHA, your local status, remote branches and heads, open/recent PRs, Issues, comments, assignments, approved change requests and Actions. Identify work completed or in progress by other teammates. Do not rely on conversation memory or an old ZIP. If remote access fails, stop potentially overlapping implementation.
2. Read the governing Master, WorkStages, unified plan and current-stage acceptance/dependencies. GitHub records evidence and decisions; a newer draft or comment is not automatically an approved scope change.
3. Confirm stage, prerequisites, authorized operations, one accountable writer and independent reviewer. Use a shared Issue or explicitly scoped existing Issue with a recorded claim and owner confirmation. Recheck overlap before writing; if conflict exists, coordinate instead of duplicating work.
4. Use a focused branch from accepted main. Preserve all local edits and historical branches. No force push, destructive cleanup, direct main push or unauthorized stage transition.

## Execution and review
Implement bounded tasks, use existing contracts and tests, record meaningful evidence, failures, exact SHA, versions and reproducible commands. Update the shared Issue/PR after every meaningful work package and recheck remote state before continuing or merging. Independent exact-head review and applicable CI, owner approval and stage-specific acceptance precede merge; human/scientific acceptance is not replaced by AI review. A new commit requires re-evaluation. No self-approval. Do not claim a test passed without a result. Separate authored fixtures, reported local runs, verified hosted runs and independent real-world measurements.

## Scope and custody
Real food reconstruction is primary. Synthetic controls are auxiliary, not measured food truth. Preserve E01–E08, 35 stages, seven gates, T4/T5 core research, FAAR supporting and RDLS constraints. CR-008 permits manual external GPT/Claude results only under approved provenance and eligibility; no direct integration. CR-010 defers commercial/account scope. CR-017 governs isolated devices, backups and approved synthetic exchange. Stage 14 is open at the recorded snapshot; no training, Locked Test, external acquisition, release or Stage 15 without its applicable authorization. Consult live decisions.

Never commit credentials, private data, live databases, protected reference/held materials, restricted weights, private archives or raw sensitive logs. Share only cleared source, manifests and sanitized evidence. Keep local stores independent.

## Verification
Follow the [locked development runbook](docs/00-project/cr-017/DEVELOPMENT.md) and adjacent source documentation rules. Run relevant checks and the required complete suites on the exact candidate; report limitations if blocked. Keep documentation concise and link existing authority. Update PROJECT_STATUS and NEXT_WORK through a focused reviewed change when accepted state or priorities change; operational claims and ongoing work belong in Issues/PRs.
