# Split-half pose check (`pose-split-half-v1`)

Splits the matches of a COLMAP run into two halves that share no feature track, maps each half
and compares every camera. A photo that no split confirms is `rejected`, one confirmed by fewer
than half of the splits is `weak`.

```text
uv run --locked --no-sync python -m ai.pose_trust <run-folder> <photos> <new-folder> [--seeds 11,12,13,14,15]
```

The run folder needs `database.db` and `sparse/`. The source database is only read. Exit code 1
means at least one photo was rejected. Agreement is necessary, not sufficient: a repeated
pattern can mislead both halves. Results:
[POSE-TRUST](../evaluation/real_food/POSE-TRUST-AND-SELECTION.md). Tests: `tests/test_pose_trust.py`.
