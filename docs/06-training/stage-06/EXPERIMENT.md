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
- Example count and epoch count bound the fit and deterministic replay to at most 128 examples and 300 epochs per replay. The wall-time and peak resident-memory checks are cooperative between training or replay epochs and during checkpoint traversal. A blocking I/O call can overrun the time budget, and process RSS includes imports, Python and the storage adapter. Attempt timers cover one invocation. The fixture timer covers setup, import, interrupt, resume and candidate reporting. OS-enforced isolation remains open for larger workloads.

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

A `checkpoint@2` payload carries the generating attempt ID, the exact `experiment` and `dataset` artifact references, `config_sha256`, `algorithm`, `epoch`, two finite `parameters` and the prior checkpoint reference where present. Resume verifies the registered attempt start and each exact checkpoint pin. It rebuilds the targets from the registered lineage and replays the per-epoch seeded fit from initialization, comparing parameters and checking scheduled and interruption boundaries. If writing the terminal attempt receipt fails, a known registered checkpoint can still be used to resume. A report becomes eligible for structural review only after a terminal receipt is registered and its scores and checkpoint lineage are verified. External checkpoints and executable model formats remain outside the input format.

Run the fixture in a fresh directory after upgrading from the initial Stage 06 preview. Earlier `checkpoint@1` packets and its generic registry keys cannot serve as proof for hardened resume or candidate review. The earlier artifacts can be retained for inspection.

The demo reports candidate status for structural review only. Real-food accuracy, real metric-scale supervision, FA-MONBV, teacher training, final thresholds, model promotion and deployment remain open. See the [measured verification evidence](../../00-project/stage-06/VERIFICATION.md).
