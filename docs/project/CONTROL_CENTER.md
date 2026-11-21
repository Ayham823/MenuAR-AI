# Project Control Center

Start with the [work index](EXECUTION_ORDER.md) for priorities, review order and recorded versions.

Use the [Project Showcase](SHOWCASE.md) to present recorded results, their original inputs and individual QR codes.

The control center runs separately from the owner and customer app. Open the
generated HTML locally. GitHub Issues, pull requests and Actions remain the
authoritative records. The page reads current issue state, labels, assignees,
milestone due dates when set, and PR checks. The repository CSV supplies the
original task IDs, planned roles and priority. A missing GitHub assignee
remains unassigned. The overview counts closed issues, while individual gate
approval requires the evidence and reviewer recorded in GitHub.

```bash
gh auth status
python3 tools/project_control/project_control.py --output /tmp/menuar-control/index.html
# Add --showcase-url with the actual presentation address to include its navigation link.
```

Run from the feature checkout with read access to the private repository.
Choose a local path you can open in your browser. Regenerate the page to
refresh it. The file contains private project metadata. Keep it off public
hosting and out of Git. The dashboard receives no credentials.

## Evidence available now

| Run ID | Visuals and recorded measurements |
|---|---|
| CPU example, GLB hash prefix `6eafd36187c9` | [Contact sheet](../evidence/visual/triposr-cpu-views.png) · [Worker evidence](../evidence/TRIPOSR_WORKER_CPU.md). Includes the upstream input, the E2 preprocessed variant, and three diagnostic orthographic views of the **original-input** GLB. It uses the output whose SHA-256 matches the worker evidence. |
| `decoder_development_v1` | [Synthetic MSE chart](../evidence/visual/faar-pilot-mse.png) · [Run configuration and nine measured trials](https://github.com/Ayham823/MenuAR-AI/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f/docs/evidence/phase15/README.md). E0 is one reference and trained arms report means across seeds 47, 53 and 59. |

The contact sheet uses the [upstream TripoSR example](https://github.com/VAST-AI-Research/TripoSR/tree/107cefdc244c39106fa830359024f6a2f1c78871/examples).
Its views illustrate the mesh. Scientific comparisons need calibrated paired
renders. The stored pilot has final validation metrics. Loss curves require
capturing per-step loss data in a future run.

To close an experimental issue, attach its run ID, exact input or provenance,
split and checkpoint hashes, configuration and code revision, metrics and
resource measurements, real visual evidence when the output is visual, and
known failures. Record the independent review. Keep models, raw datasets and
restricted assets in authorized storage and link reviewable derivatives only.
Phone images require actual device runs. The app walkthrough screenshots,
phone captures and calibrated food comparison gallery are pending.

## Proposed numeric gate criteria for team review

These are draft engineering and pilot thresholds. Approve or revise them
using an authorized development sample and supervisor feedback before training
or opening the locked test. The pilot sample size below is a feasibility
screen. The final sample size and practical effect threshold require a
variance or precision calculation from development data.

| Gate | Proposed acceptance evidence |
|---|---|
| G0 | Two named owners, a reviewer per task, one written supervisor scope decision, and one agreed budget for compute, storage and weekly availability. |
| G1 | An initial licensed sample of at least 12 distinct objects across at least 3 food categories. One genuine gradient/update and one exact checkpoint replay on the selected food supervision path. |
| G2 | Zero audited object overlap or byte-identical splits. At least 3 usable paired views per pilot evaluation object. Freeze render alignment tolerance, failure policy, proposed primary metric and final sample-size calculation before locked evaluation. |
| G3 | E1 and E1-F use identical initialization, trainable blocks, optimizer, split and step budget. Run at least 3 matched seeds and report both paired metrics and failures. Record one go/no-go decision with measured time and memory. |
| G4 | One reproducible desktop run from upload through approval, QR and revocation. Proposed development targets: at least 90% successful GLBs across 10 permitted uploads, each output at most 16 MiB, and observed processing p95 at most 300 s on the documented CPU reference setup. |
| G5 | Report every locked test object and failure, paired effects with uncertainty and device behavior for at least one Android and one iPhone. Set the scientific effect and failure thresholds before opening the locked test. |
| G6 | One independent reproduction, a reviewed report, a Hebrew presentation and a documented demo including an error path. |

## Risk order and scope

1. Obtain an approved food sample with references, calibrate paired views and
   propose the trainable block, supervision and loss. Make the full-training
   decision after a bounded pilot and after recording time and memory.
2. Measure the additional effect of FAAR under a matched training budget.
   Compare to uniform sampling and disable category balancing in E3. The
   contribution is the controlled evidence for Food-to-3D, including a
   null or negative result when observed.
3. Compare preprocessing and visual artifacts on permitted development input.
   In parallel, capture the actual upload-to-customer steps and test the same
   published dish on Android and iPhone, including the inline 3D fallback.
4. Review the stacked PRs from foundation to descendants. Keep SQLite and the
   current frontend for the demo. Reassess PostgreSQL or a frontend rewrite
   only if they become a delivery dependency.

Use the existing 26 phases, [task index](TASK_INDEX_AR.md),
[decision log](../decisions/README.md) and [risk register](RISKS_AR.md).
