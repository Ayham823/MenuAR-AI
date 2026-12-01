# runner.py

Registers experiments and fits a bounded scalar model with deterministic ordering. It writes immutable checkpoints and attempts, validates resume lineage and produces review-only candidate reports.

Run `uv run --locked --no-sync python -m unittest discover -s tests -p test_stage06.py -v`. See the [Stage 06 foundation](../docs/06-training/stage-06/FOUNDATION.md) for dependencies, boundaries and record semantics.
