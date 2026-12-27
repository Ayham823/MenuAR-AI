# Changelog

This records source engineering, not academic or scientific acceptance. See [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) for live decisions and [results catalog](docs/handoff/RESULTS_CATALOG.md) for evidence.

## Unreleased — main since v0.1.0

- **Framework:** eight parallel tracks, one queue and one roadmap file that the Stages page reads (#260). The 128 issues of November and 22 old pull requests are closed by [recorded decisions](docs/00-project/CR-019-OLD-WORK.md). Every branch is kept.
- **Capture:** a marker sheet, guide, form and session check for photographing a dish (#257), not yet tried on a real one. After a run, the platform asks for the missing angles and adds the photos to the same session (#260).
- **Measurement:** one tool for accuracy, completeness, size, volume and time, level L23 (#258).
- **Real food:** complete coloured models of four public burgers without real size, level L22. Surface v2 failed on one of them, level L26 (#260).
- **Food mask:** `box-cut-v3` needs no white plate and is the default for now, level L25 (#261).
- **Data:** licences, checksums and a fetch command for the approved public data (#260). It is not stored in Git.
- **Literature:** 28 recent works and how this project differs (#259).
- **Rights:** a licence file. Each of the three students keeps their rights and may work on the project. Another student's work is covered once that student agrees to the text.
- **Phone QR:** the codes show whole and larger, so that a phone can scan them (#263). Not yet tried with a real phone.
- **Sync:** the results of 25 December are in the shared store, and `start.ps1 -Sync` no longer stops on a new computer (#264).
- **Next photo:** a benchmark tool for four ways to choose the next photo. Its runs are saved but not analysed, so there is no result yet.

## v0.1.0 — 24 December 2026

The stable version that closed development. It is an engineering baseline, not MVP v1.0.

- **AI:** six engine versions, each pinned to a commit in `configs/engines`: sparse points, textured surface v1 and v2, food masks, burger profile and plate orbit. Levels L01 to L21 with failures included.
- **Platforms:** Research & AI and Project Control share one navigation, one design and one record template. AI Playground compares versions on the same photos and keeps every trial. A 3D library compares two models and shares one to a phone.
- **Data:** versioned private collections with SHA-256 and DVC, a single-file catalog, pinned Drive deliveries, and sync that never overwrites.
- **Operations:** `start.ps1` with status, doctor and sync; offline Docker workspace; health, performance and error pages; backup and recovery.
- **Known limits:** no camera-based model of the owner's burger, one real dish measured, no second-computer acceptance, no verified true-scale AR, no trained model.

## Before v0.1.0 — engineering alpha candidate

- P01 canonical engine receipts and artifact validation.
- P02 pinned offline comparator interface and sparse geometry.
- P03 authored calibrated incremental study and next-view heuristic.
- Shared coordination files integrated in #196.
- Student integration #199 pending independent review at snapshot; CI succeeded.
- Proposed repository coordination, authored CI screenshot artifacts, and lightweight review launcher.
- Real-food inference, dense reconstruction, metric scale, trained food-specific models and verified AR remain unproven. All research candidates and original stage gates retained.

## Historical evidence

See [execution history](docs/handoff/EXECUTION_HISTORY.md) and [status](PROJECT_STATUS.md). Do not infer a release or accepted stage from this log.
