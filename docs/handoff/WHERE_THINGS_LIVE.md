# Where everything lives / أين يوجد كل شيء

One map for every computer, agent and teammate. Inventory taken 2026-12-16 at main `f6201bc`, updated 2026-12-26. Nothing was moved or deleted to make it; the rule is **add, never move or overwrite**.

## الخلاصة بالعربية

- **الكود والسجلات الصغيرة** ← GitHub فقط. كل مستوى/تجربة محفوظ في `evaluation/levels.json` و`evaluation/levels/` (L01–L23 وL25 وL26) مع ملفات النتائج في `evaluation/`، وكل إصدار محرك ملف واحد في `configs/engines/`.
- **البيانات الثقيلة** (صور، نماذج 3D، أرشيفات) ← Google Drive داخل `My Drive/MenuAR-AI/` فقط، كحزمة مؤرخة لا تُعدَّل، وبصمتها (SHA-256) مسجلة في `configs/drive-deliveries.json`.
- **على كل حاسوب** ← مجلد بيانات واحد: `MENUAR_DATA` (افتراضيًا `<repo>/.local/menuar-data`). أمر واحد يجلب الحزم ويتحقق منها ويضعها فيه.
- صور جديدة؟ ضعها في `MENUAR_DATA/captures/<التاريخ-الموضوع>/` ثم تُرفع كحزمة جديدة إلى Drive.
- لا تنقل ولا تحذف ملفًا قديمًا: البصمات تشير إلى أماكنها الحالية.

## 1. GitHub — code and small records

| What | Where |
| --- | --- |
| Engines and platforms | `ai/`, `backend/`, `capture/`, `frontend/`, `training/`, `datasets/` (manifests only) |
| Every saved level (L01–L23, L25, L26), negatives included | `evaluation/levels.json` and one file per new level in `evaluation/levels/`; result files in `evaluation/real_food/`, `evaluation/replica/`; `python -m scripts.levels list` |
| Every engine version with its pinned commit, sources and command | [`configs/engines/`](../../backend/engine_catalog.py.md) |
| Records of the versioned private data | `configs/data-versions.json` |
| Pins (SHA-256) of every Drive package | `configs/drive-deliveries.json` (append a new entry; never edit one) |
| 35 stages, 7 gates, 8 engines, 8 tracks | `configs/roadmap.json`, `docs/00-project/` |
| The single task queue and status | `NEXT_WORK.md`, `PROJECT_STATUS.md`; decisions on [#189](https://github.com/Ayham823/MenuAR-AI/issues/189) |
| Research and stage documents | `docs/01-research/` … `docs/16-final-report/` |

Git never carries photos, models, weights, databases or private archives (see `.gitignore`).

## 2. Google Drive — heavy data, immutable packages

Home folder: **`My Drive/MenuAR-AI/`**.

| Drive location | Contents | Status |
| --- | --- | --- |
| `MenuAR-AI/READY-FOR-DRIVE/` | Delivery **2026-12-14.1**: authored evidence (64 artifacts) and Blender v1 | Pinned, restore verified in cloud 2026-12-15 |
| `MenuAR-AI/sync-2026-12-16/` | Delivery **2026-12-16.1**: AR packages L05/L14, Nutrition5k L13 runs, burger pilot L12 (private), plans, receipts, UI screenshots | Pinned (bundle, 3 tar parts) |
| `MenuAR-AI/dvc-store/` | Versioned collections, stored by content. Do not edit by hand | Records in `configs/data-versions.json` |
| `MenuAR-AI/2026-12-18-Claude-results/` | Delivery **2026-12-18.1**: matching, adaptive capture and surface v2 runs with local evidence | Pinned (bundle, 2 tar parts, and 9 more files) |
| `MenuAR-AI/Datasets/` | `NU_FOOD_360x10` (22 files) and `FoodKit_dataset` (821 files) | Not pinned. FoodKit: see the last row of this table |
| `My Drive/MenuAR-AI_COMPLETE_BACKUP_2026-12-04.7z` (5.9 GB, Drive root) | Old full backup from before the current workflow | Not pinned; keep as is |
| `Ayham — Engineering Workspace/04_MenuAR_AI/Datasets/FoodKit_dataset/` | FoodKit images (per-class `images/` folders) | Not registered: licence, source and Stage 14 release not recorded; do not use as evidence until they are |

New packages go into a new dated folder `MenuAR-AI/<YYYY-MM-DD>-<topic>/` with a `SHA256SUMS.txt`, plus a new pin entry in the same PR. Existing folders stay where they are because their pins name them.

## 3. Each computer — one data folder

`MENUAR_DATA` (default `<repo>/.local/menuar-data`, ignored by Git). The Docker engines image (in progress) is to mount the same folder at `/data`. `captures/` and `scratch/` are conventions; create them when needed.

| Sub-folder | Holds | Written by |
| --- | --- | --- |
| `inbox/<version>/` | Verified copies of downloaded Drive packages | `python -m scripts.sync_data` |
| `restored/<version>/` | The extracted package (3D models, evidence) | `python -m scripts.sync_data` |
| `registry.json` | What is restored here and where the 3D models are | `python -m scripts.sync_data`; read by `launch_workspace` |
| `engine-runs/` | Outputs of the engine studies, failures included | You / engine scripts; versioned |
| `private-runs/` | Databases, screenshots and notes that stay on this computer | You; never shared |
| `dvc/`, `versions/` | Versioned collections and their restored copies | `python -m scripts.data_versions` |
| `git-history/` | The complete Git history as one file | `python -m scripts.registry bundle` |
| `captures/<YYYY-MM-DD>-<topic>/` | New original photos (with EXIF) before they become a Drive package | You / capture tools |
| `scratch/` | Temporary run outputs; safe to recreate | Any run |

Restore elsewhere with `python -m scripts.resume --drive-dir <download> --restore-into <new empty folder>`; never restore over an existing store.

## 4. Cloud sessions

Claude cloud sessions see a fresh clone plus the project's shared files (`/mnt/project-files/`). That folder is a staging copy only: anything worth keeping becomes a Drive package with a pin, as `sync-2026-12-16` did.

## Moving to another computer

1. `git clone` / `git pull` the repository.
2. Download the Drive package folder (Drive gives a zip).
3. `uv run --locked --no-sync python -m scripts.sync_data` — finds the download, checks every hash, restores into `MENUAR_DATA`.
4. `python -m scripts.launch_workspace` — results and 3D models appear without extra flags.
