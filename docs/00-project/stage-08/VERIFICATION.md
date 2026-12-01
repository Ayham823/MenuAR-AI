# Stage 08 verification report

**CR-011 technical review package**

The fresh branch starts from main `e1cbb382304b4f2b732d6eecf59027e6ecae2dc5`, the verified merge of PR #164. The registered Master and WorkStages were read directly, and their SHA-256 values matched the scope baseline. Review also covered the Stage 01 requirements, the unified execution plan, the Stage 04–07 implementation and verification, the Stage 02 preservation report and the owner decisions. [Original scope baseline](../PROJECT_SCOPE.md) · [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md) · [Unified execution plan](../CR-007-UNIFIED-EXECUTION-PLAN.md) · [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160) · [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165) · [CR-011](https://github.com/Ayham823/MenuAR-AI/issues/166)

## Work packages and evidence

| Stage 08 work | Verification |
| --- | --- |
| Automated quality and security | Preserved 108 prior Python tests and 10 browser checks. Added 14 Python and two browser regressions. The matrix uses locked installs and pinned Actions. A separate read-only job verifies scanner release checksums and checks the Python/npm locks and the tracked tree. |
| MLOps and reproducibility | Reused the Stage 06 dataset, experiment, attempt start/receipt, checkpoint replay, analysis and candidate contracts. The drill observed interruption followed by deterministic resume through epoch 240. The negative test keeps a budget-expired attempt ineligible for review. |
| Operational evidence | Safe structured HTTP correlation and training lifecycle events. The private Control Center shows measured local resources, actual service readiness, owned job counts and bounded recent request status. Isolation and failure recovery use synthetic API and browser fixtures. |
| Resources and cost | Applied JSON receive deadline and committed-blob budget. Reused cooperative Stage 06 checks. Verified estimates keep missing values unknown and all paid or accelerated execution is refused by the drill policy. |
| Backup and restore | Versioned manifest, canonical writer lock and SQLite snapshot. Tests verified corruption, missing data, manifest and sidecar rejection, timeout, insufficient budget and no destination replacement. The disposable restore validated the database, artifacts, training pins and authenticated session. |
| Scope and acceptance | Active local platforms remain Research & AI and Master Control Center. Fixed reader grants, canonical authorization, Locked Test custody and CR-008 manual-only external AI remain in force. [Technical debt register](TECHNICAL-DEBT.md) |

See the [operations architecture and runbook](../../02-architecture/stage-08/OPERATIONS.md), [Control Center screenshots](../../02-architecture/stage-08/OPERATIONS.md#monitoring-screenshots) and [CI and security verification](../../11-testing/stage-08/CI-AND-SECURITY.md).

## Initial local Windows measurement

This measurement was taken from the Stage 08 working tree before the first Stage 08 commit, with main `e1cbb382304b4f2b732d6eecf59027e6ecae2dc5` as its checked-out base. It is identified below by its manifest digest.

| Observation | Measured value |
| --- | --- |
| Source, backup and restore | Three fresh, separate synthetic paths |
| Manifest SHA-256 | `d4b38ac21375049293c3f705b805331e27242a5235b722b90ae0c4edb04b6b3e` |
| Database SHA-256 | `f0e4be0a3a8a902ddbddc238d173238f04d98bd4f998c557bea7fe713a096b87` |
| Restored size and inventory | 290,816 database bytes and 39,433 artifact bytes across 64 artifacts |
| Application verification | Seven exact Stage 06 artifact pins and one authenticated Control session round trip |
| Complete drill | 8.313 s wall clock, 10.921875 s process CPU clock, 76,918,784 B process peak RSS |
| Visible host resources | 12 logical CPUs, 16,850,169,856 B physical RAM, 57,531,269,120 B free on the fixture volume |
| Runtime capability | Python 3.12.15 and PyTorch 2.15.0+cpu. Runtime returned `torch.version.cuda = None` and `torch.cuda.is_available() = False`. Windows CIM adapter enumeration was unavailable in the execution environment. |

Process CPU is cumulative. The Windows-local scanner checked both lockfiles with no listed advisories.

## Separate measurements from the initial reviewed commit

The rows below are distinct fixtures at `915783662dbbff2a497c0f920fa2a0bce63d8f8f`. The initial measurement above predates these.

| Run | Manifest SHA-256 | Wall time | Peak process RSS |
| --- | --- | ---: | ---: |
| Local Windows at the reviewed commit | `ab95a8ac13de46430244f14ddc88f86afc8d8f1174148c8793fc6c4de33ffd36` | 5.750 s | 74,985,472 B |
| Windows Server 2025 CI, run 46749999210 | `fa9c225cfeccd558210a0c3ae3dd04eb1d795a9f4418a37237e5aaa10163ba56` | 1.468 s | 74,764,288 B |
| Ubuntu 24.04 CI, run 46749999210 | `243e5da02128b4a4051071fa104441a5bef2baf8a9569d1001c2036e2eb946b1` | 0.465 s | 52,981,760 B |

These three fixtures verified seven exact Stage 06 pins by digest. Restored semantic replay was added in the hardening revision. [Initial hosted run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46749999210)

## Final hardening verification

The backup now checks the cooperative deadline after the final copy and validation steps and directly before atomically publishing the staged manifest. Regression tests force expiry in the last blob write, database validation and staged manifest write. Restore retains its size and free-space checks. A simultaneous admission regression verifies one winner, one 507, one committed blob and safe retry.

The revised drill loads the restored dataset through the canonical Stage 06 registry. The runner replays the checkpoint history and recomputes the stored candidate, including scores and review eligibility. The drill checks that its read-only verification preserves the restored database digest. It reports a distinct run ID, code revision and manifest digest for each invocation. Exact hardened-head results and measurements are recorded in [PR #167](https://github.com/Ayham823/MenuAR-AI/pull/167). [Technical review](https://github.com/Ayham823/MenuAR-AI/pull/167#issuecomment-7326570690)

Stage 06 replay and the backup copy have cooperative time and resource checks. The request receive timeout and committed-blob admission are enforced by the application.

## Open acceptance

The eight engines, 35 stages, seven gates and core T4/T5 protocol remain governing. OS-level worker isolation, scoped storage quotas, independent security and scientific review, advisory coverage limits, physical-device validation, real data rights and final selection at Stage 16 and Gate 01 remain open. The [legacy archive report](../stage-02/VERIFICATION.md) retains separate requirements for custody, a named human restore witness, independent acceptance and a physical or off-host copy. Stage 09 requires its own entry decision.
