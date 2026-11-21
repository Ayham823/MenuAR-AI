# MenuAR AI study guide

Use this guide to learn the techniques already used in MenuAR AI. Read the linked source and its adjacent English `.md` explanation, run the exercise, then explain the observed result in your own words. The checkboxes track personal study progress. GitHub Issues tracks project completion.

Read in order for a first pass. Chapters on the backend and research tools can be studied independently after the foundations. Use the branch specified for each exercise because the project changes are under review on separate branches.

## 1. Development foundations

| Topic | What to learn and where we used it |
|---|---|
| Ubuntu under WSL | How Linux paths, the shell and the Windows host relate. Run project commands in Ubuntu. |
| Python virtual environments and dependency pins | Use one interpreter per environment. The backend lockfile pins packages for repeatable setup. |
| Git branches, commits and pull requests | A branch isolates a change, a commit records it, and a PR provides a place to review the diff and checks. |
| Tests, fixtures and CI | A fixture gives repeatable inputs. Unit tests check one behavior, integration tests cross component boundaries, and GitHub Actions repeats the checks. |
| Source documentation | Each handwritten source or test file has an adjacent `.md` explanation. The repository checker verifies that these explanations exist and contain text. |

**Practice:** In the project root on a feature branch, run `python3 scripts/check_code_docs.py`, then open that branch's PR and find the same check under **Checks**. Explain what a successful check verifies. [Documentation checker](https://github.com/Ayham823/MenuAR-AI/blob/chore/g0-foundation/scripts/check_code_docs.py) · [Foundation PR](https://github.com/Ayham823/MenuAR-AI/pull/127)

- [ ] I can identify the active branch and Python interpreter and find its test results.

## 2. HTTP, FastAPI and the generation worker

| Topic | What to learn and where we used it |
|---|---|
| HTTP, REST and JSON | Understand request methods, path identifiers, response bodies and status codes. FastAPI exposes interactive OpenAPI documentation at `/docs`. |
| Multipart uploads and Pillow | The API receives a PNG/JPEG file, checks size, format and dimensions, and saves a normalized image under a server-generated identifier. |
| SQLite and state machines | SQLite persists jobs between processes. Job states are `queued`, `running`, `succeeded` and `failed`. |
| Workers, atomic claims and bounded retries | A separate worker claims the job, calls the provider and records the result. A retry is permitted only in an eligible failed state and has a limit. |
| Provider boundary, test doubles and GLB | The mock provider produces a fixed cube and `result.json`. GLB packages mesh data for display. The provider boundary is where an actual model can be integrated later. |

**Practice:** Follow the local setup on the dish-review branch, then create a dish and upload a PNG in the owner UI. In `/docs`, inspect the job while the worker is stopped, start the worker and check the new state. Explain why the HTTP upload can return before the GLB exists. [Backend setup and route reference](https://github.com/Ayham823/MenuAR-AI/blob/feat/dish-review-ownership/backend/README.md) · [Queue and worker implementation](https://github.com/Ayham823/MenuAR-AI/pull/131/files)

- [ ] I can trace an uploaded file through the API, queue, worker and GLB preview.

## 3. Authentication, ownership and publication

| Topic | What to learn and where we used it |
|---|---|
| Authentication and authorization | Authentication identifies the owner. Authorization checks whether that owner can inspect or change the requested dish, image, job or model. |
| Tokens, SHA-256 and browser sessions | The local CLI provisions random owner tokens. The app stores token digests and uses expiring browser sessions with HttpOnly and SameSite cookie settings. |
| Browser write protection | The backend checks the origin and action header for relevant browser writes. The UI treats user-provided names and descriptions as text. |
| Approval and publication state | A processed asset is ready for review. Approval and publication are distinct steps. Unpublishing or replacing the image removes public access to the old result. |
| Migration and access tests | The SQLite migration preserves legacy jobs. Tests exercise two independent owners and an anonymous client through allowed and denied paths. |

**Practice:** Using the dish-review branch and a local account, approve and publish a processed dish. Open its public link in an unsigned-in browser session, then unpublish and refresh the link. Explain the difference between owning a dish and the public having access to its published asset. [Dish review and ownership tests](https://github.com/Ayham823/MenuAR-AI/blob/feat/dish-review-ownership/backend/tests/test_dishes.py) · [Publication implementation](https://github.com/Ayham823/MenuAR-AI/pull/132/files)

- [ ] I can explain who may access a draft, an approved asset and a published asset.

## 4. Dataset preparation and leakage prevention

| Topic | What to learn and where we used it |
|---|---|
| JSON schema, provenance and data rights | The manifest describes sample IDs, object IDs, file paths, hashes and usage rights. A valid manifest records rights information. Access and permission still need source verification. |
| File integrity and safe data paths | SHA-256 detects changed file bytes. The validator keeps asset paths inside the selected data root and rejects missing files. |
| Object-level splits | Keep every view, crop and render of the same object together. Exact duplicate bytes can be detected even if filenames differ. Derivative and near-duplicate audits need additional checks. |
| Image preparation, masks and aspect ratio | Correct orientation, trim the foreground using alpha or a supplied mask, resize without stretching and pad to the target size. Preserve provenance in the output manifest. |
| Development, validation and locked test | Use development fixtures to check tools. Reserve validation for choices and the locked test for the frozen protocol. |

**Practice:** In the research branch, run the commands below. Copy the example directory to a scratch location and change a record's `image_sha256`. Re-run the check against the copy and read the failure. [Manifest contract](https://github.com/Ayham823/MenuAR-AI/blob/feat/data-manifest-contract/docs/research/DATA_CONTRACT.md) · [Image preparation](https://github.com/Ayham823/MenuAR-AI/blob/feat/research-phases-0-11/ai/data_prepare.py.md)

```bash
python scripts/check_manifest.py data/examples/manifest_v0_1/manifest.json
python -m ai.data_prepare data/examples/manifest_v0_1/manifest.json \
  "$(mktemp -d)/prepared" --size 256
```

- [ ] I can explain the difference between a sample ID and an object ID and why random image-level splits can leak data.

## 5. TripoSR inference and training mechanics

| Topic | What to learn and where we used it |
|---|---|
| Inference, pretrained weights and model pinning | Inference executes fixed trained weights. The CPU runner pins the upstream source and verifies the checkpoint hash before reconstruction. |
| Image features, triplanes and mesh extraction | TripoSR encodes the input image, represents its scene using three feature planes and extracts a mesh from the predicted density field using marching cubes. |
| CPU profiling and reproducibility | Record the input and configuration hashes, model revision, mesh counts, elapsed time and memory. These explain the run conditions and aid comparison. |
| Tensors, autograd and the Adam optimizer | A differentiable loss produces gradients. Adam uses gradients and its accumulated state to update the trainable decoder parameters. |
| Checkpoints and resuming | Restore the model parameters and optimizer state, then compare the next update to an uninterrupted run. The current probe uses a synthetic target and a frozen scene representation. |

**Practice:** Read the inference and decoder reports. Find the vertex and face counts, peak memory, gradient magnitude and resume comparison. For a first hands-on run, try `python ai/smoke_test.py` in the research environment. Follow the measured run commands when you have the pinned dependencies and checkpoint. [CPU run and reproduction guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/research-phases-0-11/docs/research/PHASES_0_11.md) · [Decoder probe](https://github.com/Ayham823/MenuAR-AI/blob/feat/research-phases-0-11/ai/probe_triposr_decoder.py.md)

- [ ] I can distinguish inference, the decoder update/resume probe and real fine-tuning on food data.

## 6. Cameras, silhouettes and paired-view metrics

| Topic | What to learn and where we used it |
|---|---|
| Camera transforms, projection and alignment | A camera transform puts the mesh into camera coordinates. Our development renderer uses orthographic projection and shared bounds. Paired inputs must use a matching camera and alignment. |
| Silhouette IoU | Divide intersecting foreground pixels by the union of the two masks. Identical nonempty masks score 1. |
| SSIM | Compare local image structure using paired RGB images. Identical images score 1. |
| LPIPS | Compare paired images using pretrained feature activations. The optional SqueezeNet path returns 0 for identical inputs. |
| Per-object aggregation | Average views within each object, then weight each object equally in the overall result. Objects with many views should not dominate. |

**Practice:** Run `python -m ai.evaluate_views score data/examples/evaluation_v0_1/views.json` from the research branch. Confirm IoU and SSIM are both 1.0. Run the development test and find the translated-box case, which lowers IoU under the same camera. Try `--lpips` after installing the optional dependencies. [View evaluator](https://github.com/Ayham823/MenuAR-AI/blob/feat/research-phases-0-11/ai/evaluate_views.py.md) · [Research test cases](https://github.com/Ayham823/MenuAR-AI/blob/feat/research-phases-0-11/tests/unit/test_phase11_research.py)

- [ ] I can explain why an identical synthetic fixture verifies the measurement pipeline and why a model comparison still needs real reference pairs.

## 7. Controlled training pilots, adaptive sampling and ablation

| Topic | What to learn and where we used it |
|---|---|
| Matched experimental arms | Start each arm from the same decoder weights. Hold the input data, optimizer, seeds, batch size and step count fixed so the sampling policy is the intended difference. |
| Standard sampling and FAAR | Uniform sampling gives every training point equal weight. FAAR uses an exponential moving average of observed training loss, equal category mass for its adaptive component and a uniform exploration floor. |
| Checkpointing stochastic training | Save the decoder, Adam state, sample difficulty history and sampler random state. Replay the remaining updates and compare draws and weights with the uninterrupted run. |
| Ablation and metric aggregation | E3 disables category balancing only. Compare point MSE with equal-stratum MSE to see how rare groups affect interpretation. E2 changes image preprocessing while holding the model fixed. |

**Practice:** Download the [development run report](https://github.com/Ayham823/MenuAR-AI/blob/feat/faar-development-pilot/docs/evidence/phase15/development-decoder-pilot.json). Compare the interior draw counts for seed 47 and explain why the point mean and equal-stratum mean have different scales. In the research pilot branch, run `python -m unittest discover -s tests/unit -p test_faar_sampling.py -v` to verify the sampling and replay behavior. Follow the [experiment protocol](https://github.com/Ayham823/MenuAR-AI/blob/feat/faar-development-pilot/docs/research/EXPERIMENT_PROTOCOL.md) for the full CPU command.

- [ ] I can describe the isolated change in E3 and distinguish a synthetic validation loss from reconstruction quality on real food objects.

## 8. Public menus, QR codes and customer 3D views

Read [PR #136](https://github.com/Ayham823/MenuAR-AI/pull/136), the [menu route guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/public-menu-qr/backend/app/menus.py.md) and the [integration test guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/public-menu-qr/backend/tests/test_public_menu.py.md).

| Topic | What to learn and where we used it |
|---|---|
| Public read projection | Menu responses expose display names, dish IDs and descriptions. A scoped SQL query checks the active owner and published job state. The application checks for the GLB file. |
| Publication and caching | Fetches use no-store to recheck publication. Unpublishing removes the menu listing and blocks new dish and GLB requests. |
| QR payload and public origin | A QR code encodes a URL. The server uses a configured origin for shared links, so a forwarded hostname cannot choose where customers land. |
| Inline 3D and AR | The customer uses inline 3D or downloads the GLB. A compatible phone can launch an AR mode. Each phone needs a reachable origin and its AR mode has its own requirements. |

**Practice:** Follow the [local setup](https://github.com/Ayham823/MenuAR-AI/blob/feat/public-menu-qr/backend/README.md) to publish one mock dish. Open the public menu in a private window, expand its QR section and open the 3D view. Unpublish from the dashboard and refresh the public menu. Confirm that the card disappears and the old customer dish URL returns HTTP 404.

- [ ] I can explain how QR origin selection and publication checks affect a customer opening a shared link.

## 9. Pretrained inference in an application worker

Read the [worker setup](https://github.com/Ayham823/MenuAR-AI/blob/feat/triposr-worker/backend/README.md#run-with-triposr-on-cpu), the [provider companion](https://github.com/Ayham823/MenuAR-AI/blob/feat/triposr-worker/backend/app/triposr_provider.py.md) and the [measured run](https://github.com/Ayham823/MenuAR-AI/blob/feat/triposr-worker/docs/evidence/TRIPOSR_WORKER_CPU.md).

| Topic | What to learn and where we used it |
|---|---|
| Pretrained inference | TripoSR reads the uploaded image with fixed weights and produces vertices, faces and vertex colors without an optimizer. Inspect the checkpoint and output hashes in the run evidence. |
| Process isolation | The HTTP app and worker use a lightweight environment. The worker launches the pinned inference command in its separate CPU PyTorch environment and applies a timeout. |
| Staging and publication | Validate artifacts before exposing a successful job. A successful job enters owner review. Public access still requires approval and a separate publish action. |
| GLB validation and quality | GLB stores a JSON descriptor and binary geometry together. The worker checks the format and file size, while the Khronos validator checks conformance more deeply. Either check can pass when the reconstruction has visible defects. |

**Practice:** Run the mock worker and the TripoSR worker separately against the local demo and upload the same development image to each. Before publishing, compare the provider label, GLB size and model in the dashboard. Run `python -m unittest discover -s backend/tests -p test_triposr_worker.py -v` in the backend environment to observe timeout, failed-result and retry coverage without loading weights.

- [ ] I can explain why the worker reports inference failure instead of substituting a mock GLB, and distinguish vertex color from a baked texture.

## 10. Visual evidence and project traceability

Read the [Project Control Center guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/project-control/docs/project/CONTROL_CENTER.md). The dashboard joins versioned task IDs to GitHub state without introducing a second editable backlog.

- A diagnostic mesh view explains an observed output. It needs calibrated paired reference views before it can support a reconstruction-quality claim.
- A run ID, configuration, file hashes, metrics, original output and reviewer connect a figure to a reproducible experiment.
- A gate criterion states how the team decides when to advance. Draft thresholds require review on representative authorized data.

**Practice:** Generate the local dashboard, search for G4-12 and open the linked issue. Compare its issue state with the snapshot. Then trace the TripoSR contact sheet to the GLB hash in the CPU run evidence.

- [ ] I can trace a visual to its input and run and explain its evidentiary limits.

Open the [Project Showcase guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md). Compare the original and E2 inputs side by side, then scan each QR to confirm that the two result pages remain independently addressable. Rebuild with the new base URL when moving the presentation.

**Practice:** Compare both GLBs with linked camera controls. Trace the shared pretrained checkpoint in the registry and compare it with a seed-specific pilot checkpoint. Open the presentation builder and check that an experiment stays pending until a review references its exact run digest.

**Practice:** Select a tracked issue with no visual link and identify its open prerequisites. On the research showcase, compare an observed defect with the pending quality evaluation. Open the release manifest and match the archive file hashes and measured run records to the source revision.

**Practice:** Start the unified site with Docker Compose. Open the same gallery address on the computer and iPhone, and trace the iPhone AR link to its USDZ package in the release manifest. Observe that the Control Center requires its own local credential.

**Practice:** Change a reconstruction title in exhibits.json and start the [isolated preview](https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md#edit-and-preview). Confirm that the preview shows the edit while the live site continues to serve its current release. Compare the result URL and the QR destination in both builds.

**Practice:** Use Development evidence to find the same CPU run in the saved
gallery and in the worker validation notes. Explain what the saved result can
show and which steps need a fresh upload or a physical device test. See the
[showcase guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md#edit-and-preview).

### Quick Look for a new reconstruction

One job can contain a GLB for interactive 3D and a USDZ for native Quick Look.
The worker records the package digest in its result metadata. The customer
URL identifies the published job so an old link cannot serve its replacement.

**Practice:** Follow the [generated Quick Look guide](https://github.com/Ayham823/MenuAR-AI/blob/feat/generated-quick-look/backend/README.md#generate-an-iphone-quick-look-package).
Use the mock worker for a fast upload. Check that the package URL appears
after publication, returns the expected MIME type with HEAD, and returns
HTTP 404 after unpublishing. Try the AR action in Safari on a physical
iPhone separately to confirm native placement.

### Model units and physical AR evidence

**Practice:** Enter the measured plate diameter during a new dish upload.
Compare the longest horizontal span in the resulting USDZ with the entered
value. Place that published output on an iPhone beside the physical reference
and record what you see. Explain why package dimensions and placement
accuracy need separate measurements. Attach the run and device evidence
using the [milestone template](https://github.com/Ayham823/MenuAR-AI/blob/feat/measured-plate-scale/docs/templates/AI_AR_EVIDENCE.md).

## Topics to add when implemented

- [ ] Real food data access, verified licenses and calibrated reference views.
- [ ] Fine-tuning and controlled FAAR/E2/E3 comparisons on approved, object-disjoint food data.
- [ ] Baked textures and reconstruction quality on authorized restaurant photos.
- [ ] Physical-device QR scanning and AR verification on Android and iOS.
- [ ] Frozen evaluation protocol, locked test analysis and end-to-end reproduction.

## Add a topic with each relevant change

Update this file in the same PR that introduces a substantive technique or tool. Put it in the closest chapter, link the implementation or evidence, and add a small exercise with an observable result. Move a topic from the planned list into a chapter once its implementation and verification exist. Keep the guide in English.

```markdown
### Topic name

- Concept: Define the idea and why it matters here.
- Where we used it: Link to the code, test, PR or evidence.
- Practice: Give one command or short exercise and the expected observation.
- [ ] I can explain the concept and reproduce the observation.
```
