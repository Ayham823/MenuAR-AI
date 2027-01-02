# MenuAR AI

## Windows x64 quick start | Product and FA-MONBV

Install Git for Windows, Node.js 22.12+ (tested with 22.17.1) and either Python 3 with pip and venv on PATH or uv 0.13.0. Use a short writable folder. Network access is needed for setup. A full Git clone supplies historical engine and research revisions. GitHub ZIP lacks these objects.

```powershell
git clone -c core.longpaths=true https://github.com/Ayham823/MenuAR-AI.git
cd MenuAR-AI
.\MenuAR.cmd setup
```

Setup creates local Python environments, installs the frontend with npm ci, builds it, checks the four product engines and E06, tests an isolated API, runs the research tests and reproduces the matched PoC-02 report. It installs uv locally if needed. Use a fresh clone, not an existing development checkout with unsaved changes.

| Command | Purpose |
|---|---|
| `MenuAR.cmd product` | Product with E06 at http://127.0.0.1:5182/start?guided |
| `MenuAR.cmd phone` | Private LAN HTTPS with automatic IP detection. Open the printed URL followed by /start?guided. The local certificate is self-signed. |
| `MenuAR.cmd lab` | Interactive PoC-01 lab |
| `MenuAR.cmd all` | NBV-00 through NBV-06, PoC-01 snapshots, NBV-05.2 archive audit and replay, matched PoC-02 |
| `MenuAR.cmd plan` | Recompute camera angles and check the seven historical selections from pizza inputs |
| `MenuAR.cmd poc02` | Re-evaluate the 22 matched paths using verified stored meshes and measurements |
| `MenuAR.cmd rebuild` | Expensive optional fresh CPU builds across seven budgets and matched PoC-02, in a new .local/portable/fresh-* folder |
| `MenuAR.cmd verify` | Repeat readiness checks and tests without reinstalling dependencies |

In PowerShell prefix commands with `.\`. Run one research command at a time. Reports are under `.local/portable/lab/results`. For PoC-02 open the newest `poc02/runs/*/scene.html`. The public [archive](evaluation/product/evidence/pizza-01) contains the original measurements. The generated working copy maps sanitized plan identifiers to local cache identifiers and records the mapping in relocation.json. It retains original fingerprints, verifies mesh hashes and compares paired.csv and per_view.csv against the archived run. It never writes into research/. The experiments share camera calibration and geometry.

The additional pancake simulation pack under scripts/portable is derived from Kenney Food Kit (CC0), checked against the digest in nbv05_viewer.py. Local accounts, TLS keys, private databases and unrelated optional training datasets are not transferred. No phone is needed for offline replay.



Research project: reconstruct real food from multiple images, guide the next camera view, learn food-specific reconstruction and scale, and eventually provide true-scale AR.

**Development resumed on 25 December 2026 on the whole project.** [CR-019](docs/00-project/CR-019-PARALLEL-FRAMEWORK.md) is the approved framework and [NEXT_WORK](NEXT_WORK.md) lists the tasks. [PROJECT_STATUS](PROJECT_STATUS.md) says what works and what does not. The last stable version is v0.1.0 of 24 December. All levels, experiments and results are kept. [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority. Data acquisition, weight use, real capture, training, publication and stage changes each need a recorded release.

## Start here / ابدأ هنا

**[Project Home — live status, decisions and team work](https://github.com/Ayham823/MenuAR-AI/issues/189)** is the single entry point. Read it before starting any task. Check the live scope and applicable approvals before doing work.

| What you need | Where to look |
| --- | --- |
| Where are we now? / أين وصلنا؟ | [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) |
| Technical status and evidence | [PROJECT_STATUS](PROJECT_STATUS.md) |
| Pending work and where to resume / العمل المتبقي | [NEXT_WORK](NEXT_WORK.md) |
| Engineering plan, DEV-00 to DEV-13 / الخطة الهندسية | [Main engineering plan](docs/handoff/DEVOPS_MASTER_PLAN_V1.md) |
| Run it on a second computer / تشغيل على حاسوب ثانٍ | [Second computer](docs/handoff/SECOND_COMPUTER_SETUP.md) · [Viewer and releases](docs/handoff/VIEWER_AND_RELEASES.md) · [Results catalog](docs/handoff/RESULTS_CATALOG.md) |
| New student setup | [START_HERE](docs/handoff/START_HERE.md) |
| Original academic plan | [Master](docs/00-project/references/MenuAR_AI_Master.docx) · [WorkStages](docs/00-project/references/MenuAR_AI_WorkStages.docx) |
| Rules for AI agents | [AGENTS](AGENTS.md) |

The open formal stage is data collection and qualification (Stage 14). The engineering foundation is integrated on main. One public bread dish has a textured surface, one public steak has a measured shape, and four public burgers have complete models without real size; the owner's own burger photos do not reconstruct yet. Original stages, gates, research hypotheses, decisions, and historical contributions remain intact. Older branch and issue identifiers are references, not active assignments.

## Development

For an independent local workspace, run `uv run --locked python -m scripts.launch_workspace`.
To bring the latest Drive data (3D packages, evidence, photos) onto this computer, download its
Drive folder and run `uv run --locked python -m scripts.sync_data` first ([how it works](scripts/sync_data.py.md)).
Private data with a history (trials, 3D results, inputs) is versioned with DVC and checked with SHA-256:
`uv run --locked python -m scripts.data_versions status` ([how it works](scripts/data_versions.py.md)).
On Windows, `.\start.ps1 -Status`, `-Doctor` and `-Sync` report, check and update this computer
([details](scripts/workspace.py.md)). [One registry](scripts/registry.py.md) lists every level, engine version, trial and data version.
The launcher prepares a dedicated local database and prints the Research & AI and Control Center
addresses. Use the [portable workspace guide](docs/handoff/MVP_WORKSPACE.md) for the isolated
Docker mode, resumable review, and optional CPU matcher comparison.
Use [Docker startup and offline mode](scripts/container_bridge.py.md) for the local image and persistent volume.
The heavy processing engines (COLMAP/pycolmap, Blender 4.5.17, torch CPU) run in one pinned
Docker image on the same data folder: `docker compose run --rm engines check` ([build and run](scripts/engines.py.md)).

Use x86-64 Windows or Linux/WSL with Python 3.12 and uv 0.13.0. The lockfile installs the CPU-only PyTorch wheel and the pinned quality tool. See the [environment setup](docs/00-project/stage-02/ENVIRONMENT.md) for bootstrap and the separate development, testing and future training profiles.

```text
uv sync --locked
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync python -m unittest discover -s tests -v
```

Verification uses synthetic fixtures for the CPU environment, AI contracts, backend, training and browser workspaces. The [frontend runbook](frontend/README.md) covers the two active local platforms, Research & AI and Master Control Center, and the locked browser checks. Restaurant, public QR, and product account development remain deferred under CR-010.

## Project layout

| Directory | Ownership boundary |
| --- | --- |
| `ai/`, `capture/` | Versioned engine contracts, synthetic adapters, and guided capture planning |
| `backend/`, `frontend/` | Canonical development API, scoped storage, and the two local workspaces |
| `datasets/`, `training/`, `evaluation/` | Dataset and reference contracts, synthetic training/evaluation, and future research plans |
| `tests/`, `configs/`, `scripts/` | Verification, environment profiles and engineering utilities |
| `docs/` | Reference, project and evidence documentation in the [WorkStages structure](docs/README.md) |

Read the [contribution workflow](CONTRIBUTING.md) and [Stage 02 verification](docs/00-project/stage-02/VERIFICATION.md) before review. Earlier implementation remains historical material in the legacy checkout and Git history.

See the [CR-017 engineering runbook](docs/00-project/cr-017/DEVELOPMENT.md) for locked local verification and independent device setup.

## Windows AI Playground

Run .\start.ps1 from PowerShell in the checkout and open http://127.0.0.1:8767/ai/playground/runs. Every engine version is one file in [`configs/engines`](backend/engine_catalog.py.md), and all pages read it from there. See [Windows setup](start.ps1.md) and [private recovery](scripts/playground_backup.py.md). This entry point uses the native Windows CPU environment. The offline Docker viewer is a separate deployment profile.
