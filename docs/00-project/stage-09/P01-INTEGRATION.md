# P01 engine execution and real-data candidate

P01 uses the existing typed engine call, registry/configuration pins, scoped SQLite job attempts and artifact store. The Stage 09 worker verifies actual stored bytes before attaching a successful execution trace or committing a revision. It checks the authored PNG mask and the canonical checkpoint/preview documents against the current view, parent and profile. A rejected view runs E01 and E06. An adapter or artifact failure leaves the image pending and records the failed engine, error and skipped downstream stages. E07 and E08 report their fixture providers unavailable. The physical metric observation remains unknown.

Use the existing stage09 fixture to reproduce the integrated evidence, including real backup and fresh-root receipt verification.

~~~powershell
New-Item -ItemType Directory -Force .local | Out-Null
uv run --locked --no-sync python -m backend.stage09_demo .local/p01-run-unique
uv run --locked --no-sync python -m unittest discover -s tests -p 'test_engine_artifacts.py'
uv run --locked --no-sync python -m unittest discover -s tests -p 'test_stage09.py'
~~~

Choose a fresh path for each drill. For authorized job ownership, `GET /api/v1/scopes/{scope}/jobs/{job}/attempts/{attempt}` returns the stored `execution_receipt`, including versioned adapter/model, configuration, available provenance references and outcome for each engine. The existing reader grants and scope rules apply. The drill compares the source and restored interrupted and successful receipts and reports only their outcome summaries. The Research & AI and Control workspaces continue to use their existing projections.

## Reuse review

| Source | Decision for P01 |
| --- | --- |
| [#137](https://github.com/Ayham823/MenuAR-AI/pull/137) | Adapted the worker’s embedded-buffer, mesh and external-resource checks from `backend/app/glb.py` in the canonical artifact validation path, with checked buffer-view and position-accessor ranges. CR-017 uses the shared GLB envelope parser and retains its exchange contract. The validator establishes container/resource structure. Topology, quality and metric geometry require separate evidence. The old TripoSR runner informed the candidate profile below. |
| [#133](https://github.com/Ayham823/MenuAR-AI/pull/133), [#135](https://github.com/Ayham823/MenuAR-AI/pull/135) | Reviewed the TripoSR inference pins, matched-view scoring and FAAR sampling. No score or sampling run is claimed. Preserve these as candidates for approved comparison using common paired references. |
| [#138](https://github.com/Ayham823/MenuAR-AI/pull/138)–[#140](https://github.com/Ayham823/MenuAR-AI/pull/140) | Retain the evidence rendering, visual comparison and Quick Look work for later approved reuse. The canonical workspace projection, scoped grants and E08 physical checks remain the integration path. |
| [#141](https://github.com/Ayham823/MenuAR-AI/pull/141), [#142](https://github.com/Ayham823/MenuAR-AI/pull/142), [#143](https://github.com/Ayham823/MenuAR-AI/pull/143) | Reviewed known plate diameter, food preprocessing and planar reference dimensional checks. Keep scale unknown without a valid independent reference. The planar method requires coplanarity and supported uncertainty. Existing upload, identity and artifact controls remain in force. |

## Held real-data candidate

Proposed first pretrained **single-view visual comparator** is TripoSR, with upstream source `107cefdc244c39106fa830359024f6a2f1c78871` and historical runner revision `13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f`. Historical CPU runs used PyTorch `2.15.0+cpu`, four threads and mesh resolution 48. Historical weight SHA-256 `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee`, configuration SHA-256 `74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62`, and DINO config SHA-256 `b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c` are catalogue evidence from the historical PRs. The old provider profile adds `einops==0.8.2`, `omegaconf==2.4.0`, `transformers==4.57.6`, `huggingface-hub==0.36.2`, `imageio==2.38.2` and `rembg[cpu]==2.0.87` on top of the old tools profile. It also depends on native mesh/graphics tooling. These are historical pins and require a qualified separate resolved environment. The current CPU lock does not install that stack. See the exact archived files in #133 and #137.

Proposed first qualification envelope, **pending separate approval**. Use one existing, individually released development RGB image at a time, up to 4 MiB and 1024 × 1024 decoded; one CPU worker, four threads, 4 GiB worker RSS, a 300 s hard wall-time limit and a 16 MiB GLB. Confirm the exact host and enforceable limits, canonical input hash and rights, checkpoint/config hashes, runner dependency lock, output expectations, operation/expiry and isolated storage. Explicit releases are still needed for the input, weight and optional runtime (including rembg weight behavior). Use offline execution only after qualification. Historical developer measurements do not qualify the current host or new input.

TripoSR’s single-view reconstruction is a pretrained visual comparison. A true multi-view prototype needs at least two independently accepted views of the same stable object, trusted camera correspondence and a separate approved spatial/reconstruction adapter. Dimensions need an independent physical reference. Nutrition5k exploratory quarantine and the held NutritionVerse-3D and SimpleFood45 batches remain outside this candidate. The next bounded batch can wire the approved runtime as a pinned adapter, starting with an exact cleared comparator input and a separate real multi-view cohort once its scope is approved. [Owner scope](https://github.com/Ayham823/MenuAR-AI/issues/189) · [CR-017 rights holds](../cr-017/RECOVERY.md)
