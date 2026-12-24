# Changelog

This records source engineering, not academic or scientific acceptance. See [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) for live decisions and [results catalog](docs/handoff/RESULTS_CATALOG.md) for evidence.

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
