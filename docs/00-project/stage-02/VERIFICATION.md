# MenuAR AI Stage 02 Verification

**Verification date** 2026-12-01. **Stage status** Technical checks passed. Stage 02 remains open for custody, witnessed restore acceptance and formal review.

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

The restricted workspace directory `work/stage02-preservation/archive/` holds the full repository archive, including Git metadata, linked worktrees, ignored files and virtual environments. The archive uses GNU tar PAX with sparse files, ACLs, xattrs and numeric ownership. The file manifest records metadata, symlinks, hardlink groups and regular-file SHA-256. Before extraction, `sha256sum -c SHA256SUMS` passed for the archive, filesystem manifest, inventory and Git state records. The final Windows readback recomputed all four digests successfully and confirmed the saved source and native restore manifests still match.

| Artifact | Verified result |
| --- | --- |
| `MenuAR-AI-legacy-stage02.tar` | 5,313,730,560 bytes. SHA-256 `8b8663a64ff4e34a7a513bd1c87f771287a20b2ab350421805ca1a6605a4091f`. |
| `legacy-files.jsonl` | SHA-256 `be6ada9a6c01d8757ff810d9762f2f85dfdda22996442cbf9c904434e3b76cce`. |
| Storage and custody | Windows archive ACL inheritance was disabled. Windows storage and Ubuntu's VHD registration identify `C:` on disk 0, a single Intel NVMe SSD, as the backing storage for both locations. The final host check found 53,266,366,464 bytes free and no second mounted drive. Custody and independently witnessed acceptance remain pending. |

A verified copy on a separate physical device or approved off-host storage is needed to cover loss of this SSD or host. The current archive and restore provide local recovery evidence and share that failure mode. Record custody and access for the second location, then verify the archive and manifests there before relying on it for disaster recovery. The legacy originals and both recovery locations remain in place.

The first direct extraction over the Windows mount was stopped for slow transfer, and its partial output was retained. The retry streams larger blocks from the same archive to GNU tar in a separate native Ubuntu directory and computes the archive SHA-256 during extraction. Git worktree pointers are relocated inside the restore only after checking the raw restored manifest. Technical restoration and independent human acceptance are tracked separately.

The buffered extraction at `/home/win11/MenuAR-AI-stage02-restore-verified/MenuAR-AI` consumed all 5,313,730,560 archive bytes and matched the archive checksum. The raw restored file manifest matched the source manifest byte for byte before relinking 13 worktree pointers in the restore. The restored HEAD, 29 refs and all 14 worktree registrations matched. All 13 linked-worktree statuses matched. The primary tree reported one additional unstaged source test in the restore, although that file was present in the exact filesystem manifest. The original checkout's recorded refs and cached statuses were rechecked read-only and matched the original snapshot.

WSL service error `0x8007274c` interrupted the earlier fresh-index attempt and recurred after three verified pairs in the final session. No distribution was restarted or terminated. A single low-priority Ubuntu launch resumed the remaining pairs serially with timeouts and a pause between pairs. Each comparison used `git read-tree HEAD` and `git status --porcelain=v2 --branch -z --untracked-files=all` with a new `GIT_INDEX_FILE` outside the two worktrees. The check also compared the existing staged entries and HEADs, and verified that each worktree resolved to its own common Git directory.

**Native result.** All 14 original/restored worktree pairs matched, including 32 changed paths across the matched pairs. Both trees matched the archived HEAD, 29 refs and 14 worktree registrations. The restored tree passed native `git fsck --full` with exit code 0. The prior offline Windows extraction of the Git store also passed `git fsck --full` and reproduced the 29 refs. Per-pair records and the native integrity log are retained in the restricted archive's `native-final-20261201/` evidence directory.

The primary tree accounts for one of the 32 changed paths. Both native fresh indexes reported `tests/unit/test_smoke_test.py` as unstaged. Its original, restored and indexed bytes share SHA-256 `77686ecd5b85d4fdb56f416715929c027bc4e5ca31efeef69838bba4d137d38e`. The archived `.gitattributes` applies `text eol=lf`. Native `git hash-object --path=tests/unit/test_smoke_test.py --stdin` turns those same indexed bytes from blob `58471655b6623d3ddde597f2fd2a51a6f7bace1e` into normalized blob `56a46e3d27ad9c0d57895512ded3639195770825`. The original cached status omitted this change. Its bytes were preserved in the archive and restore.

## Greenfield checkout and checks

The isolated branch is `chore/stage-02-foundation`. Its layout reserves all ten WorkStages top-level implementation and support directories plus `docs/`, with documentation slots `00-project/` through `16-final-report/`. The four prior smoke scaffold files are excluded from the new tree and remain available in its parent and historical Git refs. This branch retains the Stage 01 documentation and reference files. See the [repository layout](../../../README.md#project-layout), [environment](ENVIRONMENT.md), and [task tracker](TASK-TRACKER.md).

The validation commands are `uv lock --check`, `uv sync --locked`, `uv run --locked --no-sync ruff check .`, `uv run --locked --no-sync ruff format --check .`, and `uv run --locked --no-sync python -m unittest discover -s tests -v`. Tests exercise the CPU build and synthetic tensor arithmetic and autodiff. The testing-only WSL profile uses `uv sync --locked --no-dev` in its own environment.

| Environment | Actual verification |
| --- | --- |
| Windows development | Python 3.12.14 and PyTorch 2.15.0+cpu. Lock freshness, installed dependency compatibility, Ruff lint and format, and two tests passed. The tests took 33.611 seconds. |
| Ubuntu WSL development | Python 3.12.3 and PyTorch 2.15.0+cpu. Lock freshness, Ruff lint and format, and two tests passed. The tests took 19.818 seconds. |
| Ubuntu WSL test-only | A fresh native environment synced with `--no-dev` and passed both smoke tests in 3.189 seconds. |

Both CPU builds reported CUDA and HIP as absent and `torch.cuda.is_available()` as false. PyTorch emitted an optional NumPy warning on both platforms. The synthetic checks use PyTorch tensors directly.

At the final technical review, the Windows environment passed an offline lock check, dependency compatibility, Ruff lint and format, actionlint, and both CPU smoke tests in 7.236 seconds. Git verified the greenfield head `d441c12ab1602b297266950623fd9305ab357646` descends from the registered main and preserves the 13 Stage 01 documentation and reference blobs. [Windows and Ubuntu CI at that head](https://github.com/Ayham823/MenuAR-AI/actions/runs/46533897735)

GitHub Actions is configured for hosted Ubuntu and Windows. The [initial workflow run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46529874381) failed before creating jobs. Actionlint 1.7.12 traced the parse error to the unquoted `--only-binary=:all:` argument. The workflow now uses a YAML block scalar for that command and passes actionlint. The [corrected run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46530717576) passed lint, format and two smoke tests per runner at `f51838db0f3f958a364c74eb956aa1176673c66a`. Ubuntu 24.04 ran Python 3.12.16 and Windows Server 2025 ran Python 3.12.10. Both used PyTorch 2.15.0+cpu. The PR shows the latest hosted evidence. These runs establish environment smoke behavior. Research, model selection, training, application implementation and Stage 03 remain at their scheduled boundaries.

## Acceptance still outstanding

Record archive custody, confirm restricted evidence access, and obtain a named independent human witness's disposition of the restore evidence. Confirm formal Stage 01 review, then review and decide Stage 02 on the exact PR head. Keep the original legacy checkout and assets in place.
