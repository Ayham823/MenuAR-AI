# FA-MONBV Research Lab — AI Handoff

## Project Identity

- Project: FA-MONBV Research Lab
- Foundation version: 0.1.0
- Approved plan: Master Plan V1.1
- Branch: research/fa-monbv
- Python: 3.12.x
- Location: research/fa_monbv/

## Research Mission

Develop mathematical algorithms and learned models
for optimal food photography viewpoint selection.

## Scope

- Mathematical modeling
- Camera viewpoint selection
- Coverage estimation
- Multi-objective optimization
- Food-aware decision making
- Neural gain prediction
- Hybrid decision making
- Budget-aware semantic feasibility
- Scientific evaluation

## Research Boundaries

Use existing technologies for supporting tasks.

Do not develop custom 3D reconstruction engines,
camera tracking systems or AR engines here.

MenuAR AI Product & Integration is responsible
for executing and displaying guidance decisions.

## Development Rules

1. Explain mathematics before implementation.
2. Derive and document equations.
3. Develop research code incrementally.
4. Preserve previous versions and experiments.
5. Separate simulated and real results.
6. Prevent ground-truth leakage.
7. Document human and AI contributions.
8. Require approval before advancing research levels.
9. Never claim superiority without experimental evidence.
10. Keep private research materials outside public Git.

## Continuity

Private documentation location:

%USERPROFILE%\FA-MONBV-Private\

Required documents:

- FA-MONBV-Master-Plan-V1.1-AR.md
- JOURNAL.md

The latest journal checkpoint determines
the current research and educational progress.

## Resume Procedure

1. Read HANDOFF.md.
2. Read the approved Master Plan.
3. Read the latest JOURNAL.md checkpoint.
4. Verify the current Git branch and commit.
5. Inspect pending changes.
6. Run the relevant tests.
7. Report confirmed progress and discrepancies.
8. Continue from the last verified checkpoint.

Never repeat completed work unnecessarily.

## Verification Commands

    git branch --show-current
    git log -1 --oneline
    git status --short --branch
    .\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider