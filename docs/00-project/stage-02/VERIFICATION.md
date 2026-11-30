# MenuAR AI Stage 02 Verification

**Verification date** 2026-12-01. **Stage status** Open for technical, preservation and independent review.

## Entry and change record

[CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146#issuecomment-7293896090) records the owner's limited Stage 02 exception. [PR #144](https://github.com/Ayham823/MenuAR-AI/pull/144) and [PR #145](https://github.com/Ayham823/MenuAR-AI/pull/145) merged to main. The prior entry verification found all 13 committed Stage 01 files byte-identical to the published package. The new checkout starts at `9dd9c7f792cd7ae2325539f103597c47b11396a3`. This entry relies on the owner authorization and recorded AI-assisted technical review. Formal Stage 01 peer acceptance and Stage 02 exit remain pending.

## Machine and storage snapshot

| Item | Measured result |
| --- | --- |
| Windows | Windows 11 Pro build 26300, Intel Core i7-1255U, 10 physical cores and 12 logical processors, 16,850,169,856 bytes installed RAM. Host Python 3.13.5 and Git 2.50.0.windows.1. |
| Ubuntu WSL | Ubuntu 24.04.4 LTS on WSL 2, kernel 6.6.87.2, x86-64, 12 logical processors and 8,163,364,864 bytes visible RAM. System Python 3.12.3, Git 2.43.0 and GNU tar 1.35. |
| Accelerator | Windows reports Intel Iris Xe Graphics, driver 31.0.101.4255. WSL exposes `/dev/dxg`. The inspection found no `nvidia-smi` or WSL CUDA library at the checked locations. Accelerator training remains unevaluated. |
| Initial disk space | Windows `C:` had 71,462,584,320 bytes available. Ubuntu ext4 had 946,071,801,856 bytes available at the initial check. The Windows free-space figure limits physical storage even when ext4 reports a larger virtual capacity. |
| Legacy footprint | `du -s -x -B1` reported 5,374,070,784 allocated bytes. Apparent size was 5,178,645,599 bytes. `.local/` accounts for 3,547,803,648 allocated bytes and includes experiments, weights, datasets and worktrees. |

Windows inventory used `Get-CimInstance` for OS, CPU, RAM and video, and `System.IO.DriveInfo` for capacity. Ubuntu inventory used `lscpu`, `free -b`, `df -B1 -T`, `findmnt`, and `du` on the legacy tree. The capacity check immediately before archive creation recorded 71,080,398,848 bytes free on the archive volume and 945,472,159,744 bytes free in Ubuntu ext4. The conservative archive estimate was 5,491,465,212 bytes, plus the restored tree's allocated footprint.

## Legacy preservation

The root `/home/win11/MenuAR-AI` and its nested worktrees were inspected with optional Git locks disabled. The snapshot covers 29 refs, 14 worktrees, and 76,372 filesystem entries. The primary tree was clean. Thirteen linked worktrees carried 31 unstaged file changes in total, with no staged, non-ignored untracked, or conflicted paths at inspection. The inventory found no Git object alternates or nested mounts. Nine external symbolic links resolve into the host runtime namespace and are stored as links. Extension counts include 27 likely weight or checkpoint files, seven databases, 98 mesh or AR files, and 249 images. These are inventory counts, including ignored files.

The archive files and manifests are stored outside Git in a restricted workspace directory. The restore test uses a native Ubuntu directory separate from the legacy checkout. The archive process covers the entire repository directory, including Git metadata, linked worktrees, ignored files and virtual environments. It uses GNU tar PAX with sparse files, ACLs, xattrs and numeric ownership, a per-entry SHA-256 manifest, and named file checksums. Git worktree pointers are relocated inside the restore only after checking the raw restored manifest. Archive creation and the restore check were in progress at the first PR submission. Independent acceptance is separate.

## Greenfield checkout and checks

The isolated branch is `chore/stage-02-foundation`. Its layout reserves all ten WorkStages top-level implementation and support directories plus `docs/`, with documentation slots `00-project/` through `16-final-report/`. The four prior smoke scaffold files are excluded from the new tree and remain available in its parent and historical Git refs. This branch retains the Stage 01 documentation and reference files. See the [repository layout](../../../README.md#project-layout), [environment](ENVIRONMENT.md), and [task tracker](TASK-TRACKER.md).

The validation commands are `uv lock --check`, `uv sync --locked`, `uv run --locked --no-sync ruff check .`, `uv run --locked --no-sync ruff format --check .`, and `uv run --locked --no-sync python -m unittest discover -s tests -v`. Tests exercise the CPU build and synthetic tensor arithmetic and autodiff. The testing-only WSL profile uses `uv sync --locked --no-dev` in its own environment.

| Environment | Actual verification |
| --- | --- |
| Windows development | Python 3.12.14 and PyTorch 2.15.0+cpu. Lock freshness, installed dependency compatibility, Ruff lint and format, and two tests passed. The tests took 33.611 seconds. |
| Ubuntu WSL development | Python 3.12.3 and PyTorch 2.15.0+cpu. Lock freshness, Ruff lint and format, and two tests passed. The tests took 19.818 seconds. |
| Ubuntu WSL test-only | A fresh native environment synced with `--no-dev` and passed both smoke tests in 3.189 seconds. |

Both CPU builds reported CUDA and HIP as absent and `torch.cuda.is_available()` as false. PyTorch emitted an optional NumPy warning on both platforms. The synthetic checks use PyTorch tensors directly.

GitHub Actions is configured for hosted Ubuntu and Windows. The [initial workflow run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46529874381) failed before creating jobs. Actionlint 1.7.12 traced the parse error to the unquoted `--only-binary=:all:` argument. The workflow uses a YAML block scalar for that command. The PR check page provides the latest hosted run evidence. Stage 02 provides an environment smoke check. Research, model selection, training, application implementation and Stage 03 remain at their scheduled boundaries.

## Acceptance still outstanding

Record archive custody, confirm restricted evidence access, and obtain a named independent human witness's disposition of the restore evidence. Confirm formal Stage 01 review, then review and decide Stage 02 on the exact PR head. Keep the original legacy checkout and assets in place.
