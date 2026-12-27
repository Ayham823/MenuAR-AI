# Second computer: install, restore, run and accept

This is the acceptance test of DEV-13 (queue item [Q4](../../NEXT_WORK.md#execution-queue)). It counts only when a second physical computer does it from this page alone and its owner posts the result. Tests on one computer do not replace it.

## الخلاصة بالعربية

ثبّت Git وPython 3.12، ثم نفّذ الأوامر أدناه بالترتيب في PowerShell. لا تنسخ قاعدة SQLite من حاسوب آخر، ولا تكتب فوق مجلد موجود. بعد الإعداد الأول يكفي أمر واحد في كل مرة: `.\start.ps1 -Sync`. في النهاية انشر نتيجة الخطوات 3 إلى 6 في [#177](https://github.com/Ayham823/MenuAR-AI/issues/177).

## Before you start

- Windows x86-64 with Git and Python 3.12 (the `py` launcher). About 15 GB free disk space.
- Your own GitHub account, and access to the private Drive folder `MenuAR-AI` for steps 4 and 5.
- An empty folder. Do not copy a checkout, a database or credentials from another computer.

## Steps in PowerShell

1. Get the current version. For the stable release only, add `git switch --detach v0.1.0`; it does not know data saved later:

   ```powershell
   git clone https://github.com/Ayham823/MenuAR-AI.git
   cd MenuAR-AI
   git rev-parse HEAD
   ```

2. Install and start. The first start installs the locked packages. Open the address it prints, then stop with Ctrl+C:

   ```powershell
   .\start.ps1
   ```

3. Check this computer. The result must have no `FAIL`:

   ```powershell
   .\start.ps1 -Doctor
   ```

4. Connect the shared data, once. Install Google Drive for desktop and sign in with an account that can open the folder `MenuAR-AI`. If the folder was shared with you, first add a shortcut to it in My Drive. Wait until `MenuAR-AI/dvc-store` is there, and use its path on this computer ("My Drive" has another name in other languages):

   ```powershell
   $env:PYTHONUTF8 = '1'
   .venv\Scripts\python -m scripts.data_versions remote "G:/My Drive/MenuAR-AI/dvc-store"
   ```

5. Restore everything that is shared, now and every later time, with one command. The result must have no `FAIL`:

   ```powershell
   .\start.ps1 -Sync
   ```

   It moves a clean `main` forward and restores the Drive deliveries and the newest version of each collection, checked by SHA-256. Collections go to `.local/menuar-data/versions/`. To put them in their working folders, so that the platform shows the saved 3D models and a run can continue:

   ```powershell
   .venv\Scripts\python -m scripts.data_versions update saved-3d-results
   .venv\Scripts\python -m scripts.data_versions update engine-runs
   .venv\Scripts\python -m scripts.data_versions update bread-comparison
   .venv\Scripts\python -m scripts.registry verify --fetch
   ```

6. Run one comparison in the Playground with your own overlapping JPEG photos, restart the workspace, and check that the trial is still there. A failed reconstruction is a valid result if it is saved with its reason.

To test the exchange in both directions, follow [two computers](../../scripts/data_versions.py.md#two-computers) from `git switch main`, publish one new file, and restore it on the first computer.

## What to post

The computer and Windows version, the commit from step 1, the full text of steps 3 to 5, the time of the run in step 6, and every error. Leave out user names, e-mail addresses and private photos.

## What sync does not bring

| Left out | Why, and how to get it |
| --- | --- |
| Public data sets | Fetched from their publishers: `python -m scripts.public_data fetch uco3d-hamburger`, `hilo-scene00c1` or `food-portion-burger` |
| Food Portion photos in the food mask run, with their masks and outlines | CC BY-NC 4.0, and the outlines' licence is not settled. Outlines that are already public on the branch of #261 may also be in the Git history copy |
| SQLite and COLMAP databases | Each computer has its own; linking builds them again |
| Files marked `local-only` in [`configs/data-versions.json`](../../configs/data-versions.json) | Private, or licence unknown |

## Other cases

- Linux or WSL: use the commands in [DEVELOPMENT](../00-project/cr-017/DEVELOPMENT.md) with `uv run --locked --no-sync python -m scripts.workspace doctor`.
- Docker: [start and offline mode](../../scripts/container_bridge.py.md).
- Reading results only: [viewer and releases](VIEWER_AND_RELEASES.md).
- The formal two-host drill with named roles stays in the [CR-017 runbook](../00-project/cr-017/TWO-HOST-DRILL.md), with its [device profiles](../00-project/cr-017/DEVICE-PROFILES.md) and [recovery rules](../00-project/cr-017/RECOVERY.md).
