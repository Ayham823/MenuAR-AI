# Reproducible synthetic training example

Run from the checked-out project root with the existing locked Python environment and Git available. Supply a new fixture-only directory under an existing parent.

```powershell
uv sync --locked
uv lock --check
uv run --locked --no-sync python -m training.stage06_demo ../stage06-synthetic-example
```

The command generates a dedicated research scope in the local fixture. Original packets, manifests, counts, residuals, immutable checkpoints and reports stay in that scoped artifact store. Stdout identifies their exact IDs and SHA-256 values. Each fresh fixture uses unique storage IDs. Use the report and its pins when inspecting that run.

## Experiment configuration and evidence

- Fit a two-parameter affine scalar, with labels authored by the analytic fixture equation `y = 1.5x + 0.2`. Eight distinct dish groups are used for fitting and four additional groups for validation. The model receives only the scalar observable, while the paired reference supplies the label.
- Seed 17, 240 epochs and a fixture learning rate of 0.15 define the illustration. A periodic checkpoint is written every 40 epochs. The default demonstration interrupts at epoch 80 and resumes from the saved checkpoint. Regression tests compare resumed weights and scores against the uninterrupted trajectory on the same pins.
- Compare validation MAE and RMSE in metres against the raw identity baseline on the same examples. A zero predictor is a substitute local adapter. Both metrics report count and missing count. A fully masked set yields null metric values.
- Run a separate manual-intake analysis with an unpaired export, a teacher-only reference and unresolved rights. Those cases produce explicit mask reasons and remain outside the fit dataset.
- Bound example count, epoch count, cooperative wall time and native peak process RSS. The fixture measures whole-process resident/working-set peak, which includes imports, the storage adapter and Python. Attempt timers cover one invocation, while the fixture timer covers setup, import, interrupt, resume and candidate reporting. Epoch-boundary budget checks are cooperative. The process requires separate containment before accepting larger workloads.

## Manual fixture example

The in-process intake accepts an explicit synthetic JSON packet via `ingest_manual_fixture(archive, data)`. Use the authenticated archive scope for `scope`. This example retains the result but masks its target because pairing and rights are unresolved.

```json
{
  "schema": "manual_fixture",
  "version": 1,
  "payload": {
    "scope": "example-research",
    "sample_id": "sample-21",
    "dish_group": "dish-21",
    "purpose": "synthetic_fixture",
    "pairing": null,
    "attribution": "Simulated manual export",
    "source_version": "unknown",
    "rights": "unknown",
    "length": {
      "value": 21.0,
      "unit": "cm",
      "frame": "fixture-axis",
      "support": "inferred",
      "uncertainty": null
    }
  }
}
```

## Checkpoint example

A `checkpoint@1` payload carries the exact `experiment` and `dataset` artifact references, `config_sha256`, `algorithm`, `epoch`, two finite `parameters`, and the prior checkpoint reference where present. The algorithm, source, dependency and runtime pins must match. The runner reloads the preserved dataset, rebuilds targets, and checks their pinned analysis before training continues. It uses per-epoch seeded ordering so interruption at a checkpoint needs no serialized random runtime state. Arbitrary executable model formats and external checkpoint loading remain outside the input format.

The demo reports candidate status for structural review only. Real-food accuracy, real metric-scale supervision, FA-MONBV, teacher training, final thresholds, model promotion and deployment remain open. See the [measured verification evidence](../../00-project/stage-06/VERIFICATION.md).
