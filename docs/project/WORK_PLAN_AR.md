# Work plan from G0 to G6

Based on the v1.2 master reference. The estimates below are planning anchors and should be reassessed for two contributors. Total effort is 125 tasks and 749 person-hours (619 P0 and 130 P1). GPU time is separate.

| Gate | Original target window | Tasks | Hours | Evidence |
|---|---|---:|---:|---|
| G0 | Nov 20–Dec 3, 2026 | 18 | 72 | Scope, repository, documentation, resources, licenses and owners |
| G1 | Nov 30–Dec 24, 2026 | 15 | 81 | Real inference, gradients, optimizer update and resume |
| G2 | Dec 14, 2026–Jan 7, 2027 | 16 | 86 | Data, splits, valid evaluation and initial protocol |
| G3 | Dec 28, 2026–Jan 21, 2027 | 16 | 103 | E1 and E1-F pilots, E3 and full-training budget |
| G4 | Jan 11–Feb 25, 2027 | 24 | 196 | Training, platform, GLB, viewer and a reproduction run |
| G5 | Feb 15–Mar 17, 2027 | 18 | 101 | Locked test, H1/H2 analysis and device checks |
| G6 | Mar 1–31, 2027 | 18 | 110 | Report, Hebrew presentation, demo and independent reproduction |

## Development phases

0. Project foundation
1. Environment, tools and hardware
2. GitHub, pull requests and CI
3. Scope, research questions and literature
4. Resources and licensing
5. Candidate model evaluation
6. Real inference
7. Training feasibility and checkpoint resume
8. Dataset, metadata and manifest
9. Preprocessing and masks
10. Data splits and leakage audit
11. Rendering, cameras and metrics
12. Protocol, budgets, seeds and failure policy
13. Standard fine-tuning
14. Difficulty, sampling and category balance
15. FAAR pilot
16. Full training and run tracking
17. E2 and E3 analysis
18. Backend and database
19. Worker, queue and storage
20. Mesh, textures and GLB
21. Frontend, status, preview and approval
22. QR, 3D, AR and fallback
23. Integration, security and performance
24. Locked test, results and limitations
25. Report, documentation, presentation and delivery

Verify licensed data and compute, then model feasibility, data and evaluation, standard and FAAR pilots, full training and a frozen locked test. Data, literature and the mock platform can progress in parallel. See [team workflow](TEAM_WORKFLOW_AR.md) and [task index](TASK_INDEX_AR.md).
