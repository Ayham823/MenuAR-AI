# Stage 08 CI and security verification

The foundation workflow runs the locked Python and browser environments on Windows Server 2025 and Ubuntu 24.04. Each runner checks the dependency lock, Ruff formatting and lint, all Python and Playwright tests, the Stage 06 synthetic lineage run, and a separate versioned Stage 08 restore drill. Live probes use fresh scratch data. The project keeps the existing CPU PyTorch wheel source, Python lock artifact hashes and npm lock integrity values.

The separate read-only Ubuntu security job scans the committed `uv.lock` and `frontend/package-lock.json` against the OSV advisory database. It scans a `git archive HEAD` snapshot with Gitleaks and suppresses matched secret values. It does not read ignored datasets, worktrees, the local archive or credentials. Advisory or secret findings fail the respective steps. The binary releases are pinned and SHA-256 verified before execution. [OSV Scanner releases](https://github.com/google/osv-scanner/releases/tag/v2.7.1) · [Gitleaks releases](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1)

All action references use full pinned commits. Test and scan jobs explicitly check out and verify the submitted head SHA. The workflow grants only repository content read access, disables credential persistence and runs on `pull_request`, `push` to main, or explicit dispatch. It uses no deployment step, paid endpoint, PR write token or production secret. Lockfile auditing sends package names and versions to the advisory service. Scan results represent the database at execution and have no independent security acceptance. [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)

## Failure coverage

- Slow JSON bodies yield 408. A following valid body reaches the application and its request ID is distinct.
- Committed-blob admission preserves idempotency, rejects excessive use before publication, and leaves a rejected request key available for a permitted retry.
- Two contenders reach the canonical writer transaction together when the remaining committed byte budget fits one payload. One artifact is admitted and the loser receives 507 without a committed blob. Replay and an affordable retry are verified.
- Disposable restore tests reject missing and corrupt committed blobs, corrupt databases, mismatched manifest digests, unpinned sidecars, unsafe IDs, timeout, insufficient budget and Locked Test purpose. A competing writer cannot enter the snapshot transaction during the blob copy.
- Injected expiry during the final blob write, database validation and staged manifest write leaves the final manifest unpublished. The hosted drill exercises restored canonical dataset access and checkpoint and candidate replay. A separate unit test rejects a digest-valid but semantically inconsistent candidate report.
- Scoped operational evidence verifies exact identity and scope filtering, fixed contexts, resource unknowns, readiness recovery, approved metadata only and paid-execution denial.
- The Stage 06 cooperative timeout records failure and remains ineligible for review. Existing checkpoint replay, contract, version and independent-custody checks continue to run.
