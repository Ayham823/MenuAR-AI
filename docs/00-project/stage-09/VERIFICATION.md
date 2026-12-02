# Stage 09 verification

**CR-012 foundation integration review package**

The checkout starts at verified main `fb565bd1524c24695364a4f0edf050e4dc0ec7c2`, the recorded merge of PR #167. CR-012 records owner authorization for Stage 09. Independent scientific, academic, security and archive acceptance remain open. The registered Master and WorkStages digests matched the scope register. [CR-012](https://github.com/Ayham823/MenuAR-AI/issues/168) · [Stage 08 merge](https://github.com/Ayham823/MenuAR-AI/pull/167) · [Scope register](../PROJECT_SCOPE.md)

Scope review included original Master and WorkStages, Stage 01 requirements, unified plan, Stage 04–08 implementation and verification, and CR-008, CR-010 and CR-011. [Unified plan](../CR-007-UNIFIED-EXECUTION-PLAN.md) · [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md) · [Stage 08 debt](../stage-08/TECHNICAL-DEBT.md) · [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160) · [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165) · [CR-011](https://github.com/Ayham823/MenuAR-AI/issues/166)

## Reproduce with the locked environment

Run from the checkout root. Choose a fresh path for each drill. Use a clean checkout for revision-specific evidence. The drill prints the checked-out Git revision, run ID, manifest and database digests, lineage, elapsed time and process and host measurements.

~~~console
uv sync --locked
uv lock --check
uv run ruff check .
uv run ruff format --check .
uv run python -m unittest discover -s tests -v
uv run python -c "from pathlib import Path; Path('.local').mkdir(exist_ok=True)"
uv run python -m backend.stage09_demo .local/stage09-verification
npm --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm --prefix frontend run browser:install
uv run node --test --test-concurrency=1 frontend/tests/stage07.test.mjs frontend/tests/stage09.test.mjs
uv run python -m frontend.demo --stage09
~~~

On Ubuntu use `npm --prefix frontend run browser:install:linux`. Set `MENUAR_SCREENSHOTS` before running browser tests so the desktop and mobile screenshots are saved and the Stage 07 screenshot check runs. The preview prints a direct loopback URL. Its disposable fixture operator enables the aggregate projection. Browser access stays read-only.

## Deliverables and evidence

| Requirement | Evidence |
| --- | --- |
| S09 worker and engines, R-02 and R-18 | Versioned HTTP capture and scoped jobs. Two adapter profiles exercise E01–E06. Checks cover duplicates, stale revisions, pin mismatches, malformed adapter output, interruption, safe retry and storage admission. E07 and E08 remain separate contracts. |
| Capture and evidence | Two accepted views and one rejected view per scope. The first accepted view has a checkpoint without preview geometry. A result pins the second revision and its authored geometry. Per-image records distinguish measured resource observations, inferred geometry and unavailable physical capabilities. |
| RDLS and experiment | Same-scope origin binding with rights and paired reference. Registered dataset revision 2 contains eight training and four validation targets. The CPU fixture saves interruption and resume, identity baseline results and a review-only candidate report. |
| Security and access | Local page context revalidation, fixed readers, cross-scope and custody-purpose denial, typed projections and stale-view clearing. An opt-in synthetic aggregate pins its research source digest. |
| Recovery | The Stage 08 snapshot reuses the canonical store. The restore verifies stored digests, recomputes the Stage 06 candidate and verifies both workspace records and projection lineage. A regression refuses replay and backup when a committed preview is corrupt. |
| CI and visual verification | The matrix checks out the exact submitted commit and runs locked setup, lint, formatting, all Python and browser tests, and three synthetic drills. The security job verifies release checksums and scans both locks and the tracked tree. |

[Architecture, workflow diagrams and screenshots](../../02-architecture/stage-09/FOUNDATION-INTEGRATION.md) · [CI scanner scope](../../11-testing/stage-08/CI-AND-SECURITY.md)

The Windows development-tree drill restored 93 artifacts, replayed all 12 targets and verified both scoped projections. It reported 12.563 s wall time, 10.90625 s process CPU, 88,248,320 B peak process RSS, 12 logical CPUs, 16,850,169,856 B host RAM and CUDA unavailable. Run ID `6f8538283e244b9facba226455e4e8e7` used the Stage 09 working tree before the first Stage 09 commit. Exact-commit local and hosted runs are recorded separately in the pull request. Scalar MAE exercises the comparison machinery on a constructed fixture.

The first full Python run showed that PyTorch's lifetime peak RSS affected later worker checks when the earlier CPU smoke tests imported it into the test process. The same CPU-only and autograd assertions now run in bounded subprocesses, and the Stage 09 regression separately exercises the worker memory rejection. The worker cap was retained.

## Final hardening

The per-result TrainingLink is now a canonical registry binding. Research publication derives the evaluation and all visible pins from that link and the verified candidate. A read or export replays the checkpoint lineage, checks the registered interruption receipt against the exact resume checkpoint and recomputes the evaluation through the canonical runner. Schema-valid but wrong counts, scores, IDs or lineage fail the comparison. A Control projection must match the verified source and retain its exact registered digest. The separate server-held grant must still authenticate the recorded research identity when the aggregate is read. The restore drill rederives both views from the restored store and reports the result. [Technical review](https://github.com/Ayham823/MenuAR-AI/pull/169#issuecomment-7330552198)

Each accepted image records E01–E06 in execution order. A rejected image records E01 and E06. The ordered model and implementation pins match the configuration and registrations, and the trusted worker is the only publisher of execution traces. The previous single-model Stage 05 evidence remains readable. The Stage 09 stored projection version changed to require the registered evidence link. Earlier disposable fixture projections cannot certify an evaluation and require a fresh fixture run. The workspace response stays version 1.

Exact-commit test results and measurements are recorded on [PR #169](https://github.com/Ayham823/MenuAR-AI/pull/169). The first local browser rerun exposed a Windows wait in the Git provenance subprocess while the preview held its shutdown pipe open. Git provenance now uses null stdin and a bounded timeout. The bounded replay is a local verification operation with cooperative limits; it offers no production performance or scientific acceptance evidence.

## Backup manifest reporting correction

The drill at `db31faa95ccc337df2d5a9b29f69c34c6be93a6f` used the correct SHA-256 when restoring the backup. A variable reused during workspace verification caused its JSON field `backup_manifest_sha256` to report the Control projection digest. The reporting fix keeps both digests separate. The regression hashes `backup/manifest.json` directly and confirms that the output differs from both stored workspace projection digests. [Reporting review](https://github.com/Ayham823/MenuAR-AI/pull/169#issuecomment-7350807680)

The retained local manifest for run `35d37154088a427083b81bc71e2450b7` was independently hashed as `41e1ddeb47a9bca930831c7ead034b5f5418b2019b2ef12ac3921a060b5835d1`. Its previously reported value matched the stored Control projection. The earlier foundation run at `3287c7db8a50f1e2065d00155712ab4e41a1d6c7` had a correct local manifest digest. The affected hosted run published no manifest files as artifacts. Its prior values remain identified as projection digests, and fresh exact-commit manifest results are recorded separately. [Original hosted run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46909236343) · [Corrected evidence](https://github.com/Ayham823/MenuAR-AI/pull/169)

## Open limitations and review

| Risk or follow-up | Boundary |
| --- | --- |
| Worker orchestration and recovery | Synchronous local processing uses SQLite serialization and cooperative elapsed-time and RSS checks. The existing store recovery quarantines abandoned unreferenced files. Durable queueing, OS isolation, multi-worker behavior and production recovery remain open. |
| Research and scientific acceptance | Actual screening, food geometry, calibration and FA-MONBV utility are unvalidated. Rights, independent references and scientific thresholds follow the established research protocol. Final selection occurs during Stage 16 and Gate 01. |
| Projections and promotion | The current aggregate is fixture-only and explicitly authorized. Broader read scopes, new transfer policies, reviewed promotion, rollback and production access remain open. |
| Legacy archival obligations | The synthetic restore is separate from legacy archive custody and independent human restore acceptance. A named witness and separate physical or off-host backup remain open. |
| Stage completion | Technical results are submitted for review. The 35 stages, eight engines, seven gates and T4/T5 protocol remain governing. Stage 10 requires separate authorization. |

[Legacy preservation verification](../stage-02/VERIFICATION.md)
