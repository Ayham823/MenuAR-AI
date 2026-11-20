# Two-person development workflow

| Workstream | Ownership | Tasks | Estimated hours |
|---|---|---:|---:|
| P1 | Data, image preparation, models, training and FAAR | 62 | 375 |
| P2 | Platform, worker, QR/AR and independent evaluation | 63 | 374 |

The other contributor reviews each task. Personal GitHub assignments are pending. Continue independent work until the teammate starts. See [team coordination](https://github.com/Ayham823/MenuAR-AI/issues/1), [P1](https://github.com/Ayham823/MenuAR-AI/issues/128), [P2](https://github.com/Ayham823/MenuAR-AI/issues/129) and the [task index](TASK_INDEX_AR.md).

P1 can use local CLI tools and files. P2 can use a mock provider and licensed fixtures for the platform and evaluator. Agree on input formats, coordinate axes, units, camera metadata and masks before integration. Keep the provider interchangeable and pin the interface. The real worker should ultimately produce `model.glb` and `result.json`.

```json
{"schema_version":"0.1","status":"succeeded","model_path":"model.glb","elapsed_seconds":1.0,"provider":"mock","error":null}
```

For failures use `status=failed`, `model_path=null` and an error code. Use `object_id`, split, category, paired prediction/reference paths, camera metadata, masks, units and hashes for evaluation. Label mock results explicitly. Keep locked data outside development decisions. Review progress weekly for 30–45 minutes and demonstrate work every two weeks.

Work in task-specific branches, preserve one English companion per handwritten code/test file and publish English PRs with checks and evidence. Request peer review before closing a task. At 25 hours per person per week with a 20% buffer, 749 hours takes approximately 19 weeks. At 16 hours each, it takes approximately 30 weeks.
