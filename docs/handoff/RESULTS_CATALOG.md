# Results catalog — 13 December 2026

The table below is the snapshot of 13 December. Newer results are levels: they live with saved metrics and reproduction commands in [`evaluation/levels.json`](../../evaluation/levels.json) and [`evaluation/levels/`](../../evaluation/levels/README.md). Use `python -m scripts.levels list|show|compare|reproduce`, `python -m scripts.registry list` or the AI Evolution page. This is a compact source-linked index, not a new model/dataset registry, evidence store or permission to publish. Actual bytes stay in their existing authorized store. Read [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) before use. The original Master, WorkStages, E01–E08 and all research extensions are unchanged.

| Evidence | Classification and status | Exact source / evidence |
| --- | --- | --- |
| P01 engine integration | Authored engineering; no real food | [#190](https://github.com/Ayham823/MenuAR-AI/pull/190), [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49120497334) |
| P02 TripoSR interface | Authored worker double; actual inference held | [#191](https://github.com/Ayham823/MenuAR-AI/pull/191), [qualification guide](../00-project/stage-09/P02-COMPARATOR.md) |
| P03 calibrated geometry | Authored sparse points; unknown physical scale | [#192](https://github.com/Ayham823/MenuAR-AI/pull/192) |
| Incremental study and next-view heuristic | Authored five-view study; reported 164–223 sparse points, not a real-food surface | [#193](https://github.com/Ayham823/MenuAR-AI/pull/193), [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49142651800) |
| Integrated engineering baseline | Merged #195; 291 Python and 16 browser checks per OS reported | [#195](https://github.com/Ayham823/MenuAR-AI/pull/195), [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49155649924) |
| Organization baseline | #196 merged; source at 0c126dc20086738d030541a067d581ab95c96128 | [#196](https://github.com/Ayham823/MenuAR-AI/pull/196), [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49158233052) |
| Student negative view result | Authored trial, reported zero of six successful registrations; preserve failure | [#194](https://github.com/Ayham823/MenuAR-AI/pull/194), [#197](https://github.com/Ayham823/MenuAR-AI/pull/197) |
| Capture diagnostics | Corrected candidate; preserve original contribution | [#187](https://github.com/Ayham823/MenuAR-AI/pull/187), [#198](https://github.com/Ayham823/MenuAR-AI/pull/198) |
| Combined student candidate | #199 exact-head CI succeeded; independent human review not recorded at snapshot; not merged | [#199](https://github.com/Ayham823/MenuAR-AI/pull/199), [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49165845391) |
| Nutrition5k | Exploratory RGB/depth pairs, quarantined; no metric or training claim | [#186](https://github.com/Ayham823/MenuAR-AI/pull/186), [results](../05-datasets/stage-14/NUTRITION5K-EXPLORATORY-RESULTS.md) |
| Real food, dense mesh, physical measurement, trained model, AR | Not proven in integrated prototype | [#189](https://github.com/Ayham823/MenuAR-AI/issues/189), [Stage 14](https://github.com/Ayham823/MenuAR-AI/issues/180) |

For each new reviewed result, link the existing receipt and record: exact source commit, run/attempt ID, classification (authored / real observed / inferred / unknown), input and output digests, model/config/calibration IDs, measurements with units, failures, intended audience, approval/retention reference and location. Do not include credentials, private filesystem paths, private payloads, held references or Locked Test content in Git. A GitHub CI artifact is not scientific evidence or permanent storage; its retention and access are limited. Use the existing registry and [exchange protocol](../00-project/cr-017/EXCHANGE.md) rather than a parallel database.

[Viewer and releases](VIEWER_AND_RELEASES.md) · [Live coordination](https://github.com/Ayham823/MenuAR-AI/issues/189)
