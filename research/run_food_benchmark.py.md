# Licensed food benchmark

Run from the checkout using the backend Python. Supply a real development manifest validated by `scripts/check_manifest.py`, a **new** destination and the same research runtime, assets, and research Python used by the production CPU worker. Set `MENUAR_U2NETP_WEIGHTS` for L3, `PYTHONPATH` for the USDZ exporter, and `OMP_NUM_THREADS=4` for the reference comparison.

```sh
python -m research.run_food_benchmark --manifest "$DATA/manifest.json" --output "$RUN/attempt-01" \
  --runtime "$RUNTIME" --assets "$ASSETS" --research-python "$RESEARCH_PYTHON" \
  --level triposr --level preprocessing --level segmentation
```

An optional repeatable `--object` restricts the cohort. The runner posts actual photo bytes through FastAPI, processes one queue item at a time, and writes the private owner database, per-job artifacts, cohort provenance and an append-only JSONL record. HTTP validation failures and generation failures count as attempts. Elapsed time starts before upload and ends after the worker returns; no LAN or physical AR time is included. Model-stage timings and peak RSS come from the child runner. Start each repetition in a different output directory. Use the per-record input hashes to join comparisons. An interrupted job can be identified in its store even if it never completed a JSONL row.
