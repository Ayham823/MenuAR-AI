# Second computer: install, restore, run and accept

This is the acceptance test of DEV-13 (queue item [Q4](../../NEXT_WORK.md#execution-queue)). It counts only when a second physical computer does it from this page alone and its owner posts the result. Tests on one computer do not replace it.

## الخلاصة بالعربية

ثبّت Git وPython 3.12، ثم نفّذ الأوامر أدناه بالترتيب في PowerShell. لا تنسخ قاعدة SQLite من حاسوب آخر، ولا تكتب فوق مجلد موجود. في النهاية انشر نتيجة الخطوات 3 إلى 6 في [#177](https://github.com/Ayham823/MenuAR-AI/issues/177).

## Before you start

- Windows x86-64 with Git and Python 3.12 (the `py` launcher). About 15 GB free disk space.
- Your own GitHub account, and access to the private Drive folder `MenuAR-AI` for steps 4 and 5.
- An empty folder. Do not copy a checkout, a database or credentials from another computer.

## Steps in PowerShell

1. Get the stable version:

   ```powershell
   git clone https://github.com/Ayham823/MenuAR-AI.git
   cd MenuAR-AI
   git switch --detach v0.1.0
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

4. Restore the approved deliveries. Download the folders named in [`configs/drive-deliveries.json`](../../configs/drive-deliveries.json) from Drive, then:

   ```powershell
   .\start.ps1 -Sync
   ```

5. Restore the versioned data. Install Google Drive for desktop, wait until the folder `MenuAR-AI/dvc-store` is there, and use its path on this computer:

   ```powershell
   .venv\Scripts\python -m scripts.data_versions remote "G:/My Drive/MenuAR-AI/dvc-store"
   .venv\Scripts\python -m scripts.data_versions restore playground-trials
   .venv\Scripts\python -m scripts.data_versions restore engine-runs
   .venv\Scripts\python -m scripts.registry verify --fetch
   ```

6. Run one comparison in the Playground with your own overlapping JPEG photos, restart the workspace, and check that the trial is still there. A failed reconstruction is a valid result if it is saved with its reason.

To test the exchange in both directions, follow [two computers](../../scripts/data_versions.py.md#two-computers) from `git switch main`, publish one new file, and restore it on the first computer.

## What to post

The computer and Windows version, the commit from step 1, the full text of steps 3 to 5, the time of the run in step 6, and every error. Leave out user names, e-mail addresses and private photos.

## Other cases

- Linux or WSL: use the commands in [DEVELOPMENT](../00-project/cr-017/DEVELOPMENT.md) with `uv run --locked --no-sync python -m scripts.workspace doctor`.
- Docker: [start and offline mode](../../scripts/container_bridge.py.md).
- Reading results only: [viewer and releases](VIEWER_AND_RELEASES.md).
- The formal two-host drill with named roles stays in the [CR-017 runbook](../00-project/cr-017/TWO-HOST-DRILL.md), with its [device profiles](../00-project/cr-017/DEVICE-PROFILES.md) and [recovery rules](../00-project/cr-017/RECOVERY.md).
