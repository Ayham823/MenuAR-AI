# Stage 03 preliminary candidate registry

This registry covers methods, open-source components, commercial references and interface technologies. Pair it with the [11 model dossiers](../../04-models/stage-03/MODEL-CANDIDATES.md), [four data and fixture dossiers](../../05-datasets/stage-03/DATASET-CANDIDATES.md), and [engine and interface matrices](COMPARISON-MATRICES.md). Trace IDs follow [Stage 01 requirements](../../00-project/stage-01/01.02-REQUIREMENTS.md). All candidates are provisional.

See the [bibliography](BIBLIOGRAPHY.md) for author papers, code, manuals and data or model cards. An entry with provider documentation alone has no public implementation, weight card or applicable paper identified in this pass. GitHub dates record last reported pushes rather than support commitments. Candidate numbers carry no rank.

## C01 OpenCV calibration, markers and image checks

- **Trace.** E01, E02, E04. R-03, R-05, R-07. [Primary sources](BIBLIOGRAPHY.md#c01).
- **Purpose, inputs, outputs and dependencies.** RGB frames, calibration board and known marker size → checks, intrinsics, pose candidates and reprojection errors. C++/Python imgproc and calib3d.
- **Rights and development activity.** Apache-2.0 for the reviewed source. No pretrained weights required. Board design and third-party assets have their own provenance. Upstream 5.x. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Documented CPU operations. Bound resolution, corners and threads in a later fixture trial. Whole-session memory and latency were not measured.
- **MenuAR integration, reuse and alternatives.** Reuse calibration, marker detection, blur/exposure statistics and unit-aware pose outputs. Compare C02 unanchored geometry and M08 learned scale.
- **Evidence and open questions.** Official docs and active upstream. Test printing/measurement error, marker occlusion, plate reflections and angular coverage. Marker presence alone is insufficient.

## C02 COLMAP

- **Trace.** E02, E03. R-05, R-06, R-07, R-13. [Primary sources](BIBLIOGRAPHY.md#c02).
- **Purpose, inputs, outputs and dependencies.** Overlapping images → features, matches, intrinsics/extrinsics and sparse structure; MVS yields dense geometry. C++/CLI or PyCOLMAP; SQLite/Ceres among dependencies.
- **Rights and development activity.** BSD license for the COLMAP library, with separate third-party terms. Standard SIFT/SfM path needs no pretrained weights. Upstream main. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** FAQ documents CPU feature extraction and matching with reduced image size/threads when RAM is tight. The documented dense path generally requires CUDA. No CPU performance established here.
- **MenuAR integration, reuse and alternatives.** Reuse sparse CLI/workspace formats and reprojection evidence; pass calibrated data to C03 or compare M03/M05. Supply an independent scale reference.
- **Evidence and open questions.** Peer-reviewed SfM paper and CLI. Check minimal useful view set, texture repetition, failure modes and camera convention conversion.

## C03 Open3D RGB-D integration

- **Trace.** E03, E05, E07. R-06, R-08, R-10. [Primary sources](BIBLIOGRAPHY.md#c03).
- **Purpose, inputs, outputs and dependencies.** RGB-D, camera calibration and poses → TSDF, point cloud or mesh; includes geometry and registration tools. Python/C++ with CPU kernels.
- **Rights and development activity.** MIT code. No learned weights for the reviewed fusion route. Check separately sourced data and algorithms. Upstream main. Last reported push 2026-11-14 UTC, not archived.
- **Hardware and resource evidence.** Official TSDF documentation includes CPU operation. Sparse voxel settings and scene size affect RAM. Use bounded synthetic or measured depth; timings are unknown.
- **MenuAR integration, reuse and alternatives.** Reuse fusion, residual/coverage inspection and mesh extraction. Compare C02+valid depth and cache-state concepts M07.
- **Evidence and open questions.** Author paper/docs. Verify depth units, frame transforms, allocation growth and how to show unobserved cells.

## C04 SCONE

- **Trace.** E05, E06. R-08, R-09, R-12, R-16. [Primary sources](BIBLIOGRAPHY.md#c04).
- **Purpose, inputs, outputs and dependencies.** Partial scene observations and candidate camera locations → learned occupancy and predicted coverage gains. Research PyTorch implementation with 3D inputs.
- **Rights and development activity.** MIT code. Confirm the exact rights of checkpoints and ShapeNet/scene assets independently. Upstream main. Last reported push 2023-10-20 UTC, not archived.
- **Hardware and resource evidence.** Research neural components. No validated CPU runtime or VRAM minimum for the intended dish workload.
- **MenuAR integration, reuse and alternatives.** Study occupancy-to-coverage ranking and candidate scores. Compare geometric coverage and C06; geometry gain alone covers only part of FA-MONBV.
- **Evidence and open questions.** Author conference paper and research code. Check dropped views, calibration of predicted gain and portability from scenes to plates.

## C05 Temperature scaling

- **Trace.** E05. R-08, R-17. [Primary sources](BIBLIOGRAPHY.md#c05).
- **Purpose, inputs, outputs and dependencies.** Held-out logits and labels → a fitted scalar and calibrated classification probabilities. Paper method and legacy PyTorch example.
- **Rights and development activity.** MIT demonstration code; no model weights needed for calibrating an existing permitted output. Upstream master. Last reported push 2025-07-26 UTC, not archived. The author labels the example unmaintained.
- **Hardware and resource evidence.** Scalar fit on stored logits is a CPU study candidate. Input storage grows with examples/classes; no project calibration run.
- **MenuAR integration, reuse and alternatives.** Reuse calibration design and reliability curves, with separate evaluation. Compare binning or isotonic regression later under the same split.
- **Evidence and open questions.** Peer-reviewed method. The author calls the example unmaintained. Temperature scaling for class logits does not certify geometric, metric or OOD uncertainty.

## C06 MACARONS

- **Trace.** E05, E06. R-08, R-09, R-12, R-16. [Primary sources](BIBLIOGRAPHY.md#c06).
- **Purpose, inputs, outputs and dependencies.** RGB trajectory and candidate viewpoints → self-supervised coverage anticipation with reconstruction. Includes an RGB exploration research pipeline and updated SCONE components.
- **Rights and development activity.** No repo-wide license confirmed in this pass. Check code, provided checkpoints, scene and ShapeNet terms. Paper inspection can continue while reuse is unresolved. Upstream main. Last reported push 2023-12-23 UTC, not archived.
- **Hardware and resource evidence.** Neural depth and exploration setup. No validated CPU fit or local VRAM minimum; paper workloads and required asset downloads differ from dish replay.
- **MenuAR integration, reuse and alternatives.** Study coverage targets and offline replay of view rankings. Compare C04, C07 and fixed/random/coverage rules.
- **Evidence and open questions.** Peer-reviewed paper and author implementation. Check fair starts, on-the-fly learning mismatch, close-range occlusions and permissions.

## C07 AL-3DGS

- **Trace.** E05, E06, E07. R-08, R-09, R-12, R-16. [Primary sources](BIBLIOGRAPHY.md#c07).
- **Purpose, inputs, outputs and dependencies.** Candidate images, current splat reconstruction and region information → active view proposals with region consistency and pose estimation. 3DGS-related research pipeline.
- **Rights and development activity.** Repository metadata declares MIT. CUDA/3DGS dependencies, training data and any checkpoints need independent license review. MIT does not grant third-party rights. Upstream main. Last reported push 2026-03-01 UTC, not archived.
- **Hardware and resource evidence.** CUDA/scene-fitting workflow. No verified CPU path or project-sized VRAM requirement. M09 resource numbers do not transfer automatically.
- **MenuAR integration, reuse and alternatives.** Study region coverage, pose robustness and acquisition costs as design ideas for FA-MONBV. Compare C04 and C06 or transparent replay rules.
- **Evidence and open questions.** Author conference paper and repository. Confirm executable completeness and transfer from a Gaussian-splat scene to food region and scale objectives.

## C08 Effective-number class-balanced loss

- **Trace.** E01, E05, E06. R-15, R-16. [Primary sources](BIBLIOGRAPHY.md#c08).
- **Purpose, inputs, outputs and dependencies.** Training labels and class counts plus logits → loss weights based on effective sample counts. Author implementation uses TensorFlow; PyTorch data utilities are a separate reference.
- **Rights and development activity.** MIT example source. Pretrained example weights and data are outside the proposed comparison. Confirm their rights if used later. Upstream master. Last reported push 2021-08-29 UTC, not archived.
- **Hardware and resource evidence.** Weight computation is small CPU work. Training cost is set by the downstream model, sampler and image budget. No training performed.
- **MenuAR integration, reuse and alternatives.** Study class priors for supporting FAAR. Compare unweighted empirical loss, class-only correction and difficulty-only sampling with stable seeds.
- **Evidence and open questions.** Author CVPR paper and code. It studies long-tail classification. Need dish-level grouping, robust treatment of noisy labels and a check against double weighting.

## C09 Blender and glTF export

- **Trace.** E03, E07. R-10, R-14, R-18. [Primary sources](BIBLIOGRAPHY.md#c09).
- **Purpose, inputs, outputs and dependencies.** Source or synthetic meshes, materials, cameras and lights → renders, passes and glTF/GLB exports. Native Blender/Python tools and glTF exporter.
- **Rights and development activity.** Blender source is GPL under its COPYING file. Review exporter components, add-ons and asset licenses separately. No model weights required. Upstream main. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Small background synthetic renders and export are CPU study candidates. Denoising, render fidelity and scene size drive cost; no host render benchmark.
- **MenuAR integration, reuse and alternatives.** Study known-dimension render fixtures, UV/PBR export and asset validation C10. Use M10 or M11 only as generative comparators when separately feasible.
- **Evidence and open questions.** Official LTS documentation/code. Confirm pass definitions, scale axes, color management, labels, artifact licenses and Apple/Android portability.

## C10 Khronos glTF 2.0 and glTF Validator

- **Trace.** E07, E08. R-10, R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#c10).
- **Purpose, inputs, outputs and dependencies.** glTF/GLB asset and referenced buffers → validation JSON, feature/extension diagnostics and format errors. Validator CLI/JS bindings.
- **Rights and development activity.** Validator Apache-2.0. Specification terms and repository materials have distinct notices. No pretrained weights or rights to input assets are conveyed. Upstream main. Last reported push 2026-11-24 UTC, not archived.
- **Hardware and resource evidence.** CPU format validation is a study candidate with size/time limits. Viewer memory and device AR support are separate.
- **MenuAR integration, reuse and alternatives.** Reuse machine-readable export checks and supported-extension decisions. Compare C11 rendering and native C12/C13 acceptance.
- **Evidence and open questions.** Official spec and validator. Valid syntax does not establish true-scale or supported materials. Check units, PBR extensions, mesh/texture budgets and device fallback.

## C11 Google model-viewer

- **Trace.** E08. R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#c11).
- **Purpose, inputs, outputs and dependencies.** GLB/glTF plus optional USDZ and HTML attributes → interactive 3D preview and WebXR/Scene Viewer/Quick Look launch. Web component and browser rendering.
- **Rights and development activity.** Apache-2.0 source. No weights. Font/texture/model and platform permissions remain separate. Upstream master. Last reported push 2026-11-18 UTC, not archived.
- **Hardware and resource evidence.** Client browser graphics capability and device AR support matter. Host can serve small static assets on CPU. Validate rendering and memory on each client.
- **MenuAR integration, reuse and alternatives.** Study 3D fallback, comparison views and platform dispatch. Compare direct C12/C13 links and a standalone viewer.
- **Evidence and open questions.** Maintainer docs and releases. Check consistent units, user rescale behavior, WebXR availability, material support and asset fetch authorization.

## C12 Apple AR Quick Look

- **Trace.** E08. R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#c12).
- **Purpose, inputs, outputs and dependencies.** Hosted USDZ and link/OS invocation → native iPhone/iPad AR preview. Apple device/browser and asset compatibility required.
- **Rights and development activity.** Apple platform documentation and terms apply. No general rights to sample or service assets. No public engine repository or weights identified. Official provider documentation available. Public engine development cadence undisclosed.
- **Hardware and resource evidence.** Supported Apple hardware required for native AR acceptance. Iris Xe/Windows can only prepare and inspect compatible source assets.
- **MenuAR integration, reuse and alternatives.** Study native USDZ dispatch and client fallback C11. Compare C13 on supported Android devices.
- **Evidence and open questions.** Official platform documentation and gallery. Internal resource minima/update activity not disclosed there. Verify effective scale, rescaling, materials and iOS/device matrix.

## C13 Google Android Scene Viewer

- **Trace.** E08. R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#c13).
- **Purpose, inputs, outputs and dependencies.** HTTPS GLB/glTF and Android intent → native 3D/AR or caller fallback. Google app/Play Services for AR and supported device.
- **Rights and development activity.** Platform usage terms apply. No public viewer source or pretrained weights identified. Validate distribution terms for any packaged SDK or asset independently. Official provider documentation available. Public engine development cadence undisclosed.
- **Hardware and resource evidence.** Supported Android device/service required for AR performance and stability checks. Separate from the server's CPU capacity.
- **MenuAR integration, reuse and alternatives.** Study intent parameters, fallback link and validator expectations. Compare C11 WebXR and C12 iOS against the same versioned export.
- **Evidence and open questions.** Official developer docs. No sustained performance evidence for our assets. Verify device support, AR scaling, camera permissions and URLs.

## C14 Apple Object Capture

- **Trace.** E01, E03, E07. R-03, R-06, R-10. [Primary sources](BIBLIOGRAPHY.md#c14).
- **Purpose, inputs, outputs and dependencies.** Photos/RealityKit capture workflow → spatial asset using a photogrammetry session or compatible sample workflow. Apple SDK/device dependency.
- **Rights and development activity.** Apple platform and sample terms apply. Proprietary engine, no reusable general source or model weights confirmed. Official provider documentation available. Public engine development cadence undisclosed.
- **Hardware and resource evidence.** Compatible Apple device/OS required for the applicable path. No Windows/WSL inference route established.
- **MenuAR integration, reuse and alternatives.** Study guided capture/review UX and export behavior. Compare C02 for traceability and C15 for commercial capture flow.
- **Evidence and open questions.** Official API docs. No independent food accuracy, metric provenance or usable published dependency/release guarantees for this study.

## C15 Polycam commercial capture

- **Trace.** E01, E03, E07. R-03, R-06, R-10. [Primary sources](BIBLIOGRAPHY.md#c15).
- **Purpose, inputs, outputs and dependencies.** Overlapping images or device capture → photogrammetry and available asset exports. Subscription/service and device dependencies vary by workflow.
- **Rights and development activity.** Vendor terms apply to uploads, access and outputs. No public reconstruction source or weights. Approval required before uploading MenuAR data. Official provider documentation available. Public engine development cadence undisclosed.
- **Hardware and resource evidence.** Hosted/device paths and plan-specific exports. Internal hardware and peak memory undisclosed. Export-only feasibility requires an approved account and test asset.
- **MenuAR integration, reuse and alternatives.** Study capture guidance, export UX and provenance gaps. Compare C14 user flow and C02 inspectable reconstruction.
- **Evidence and open questions.** Vendor feature and help material. It establishes user-facing features. Independent dimensional error, retention and reproducibility are unresolved.

## C16 TruePlate restaurant AR menu

- **Trace.** E01, E08; supporting interface. R-03, R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#c16).
- **Purpose, inputs, outputs and dependencies.** Vendor iPhone capture and restaurant menu content → hosted dish views, level of service dependent QR menu, Android/iOS AR and optional ordering.
- **Rights and development activity.** Vendor service, content ownership/grant and terms apply. No public engine implementation or weights. Review privacy and hosted rights before any use. Official provider documentation available. Public engine development cadence undisclosed.
- **Hardware and resource evidence.** Vendor documents an iPhone capture path and supported mobile AR clients. Service-side CPU/GPU/memory undisclosed.
- **MenuAR integration, reuse and alternatives.** Study supporting dish publish, scan and customer UX. Compare a first-party QR route using P05 plus C11. Core result/level QR remains a separate requirement.
- **Evidence and open questions.** Vendor feature/help/terms only. Metric accuracy, accountability and data custody need independent evidence. No integration or scope change proposed.

# Interface technologies

The Research & AI Platform and the private Master Control Center carry core scope. The commercial Restaurant Platform remains supporting under Master §10.

## P01 FastAPI

- **Trace.** Research & AI Platform, Restaurant Platform, Master Control Center. R-18, R-21, R-22. [Primary sources](BIBLIOGRAPHY.md#p01).
- **Purpose, inputs, outputs and dependencies.** Python types and request data → validated DTOs, OpenAPI and HTTP responses. Pydantic/Starlette and ASGI server ecosystem.
- **Rights and development activity.** MIT. Downstream packages and deployment have separate terms. No weights. Upstream master. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Normal CPU API workloads; test concurrent requests and keep ML in separate jobs. No baseline throughput measurement.
- **MenuAR integration, reuse and alternatives.** Compare framework-supported validation, documented schemas, access and test clients, with Stage 01 naming the backend baseline.
- **Evidence and open questions.** Official docs and active repo. Verify authorization boundaries, idempotency, result visibility, failure recovery and whether workers stay separate.

## P02 SQLite

- **Trace.** Research & AI Platform, Restaurant Platform, Master Control Center. R-18, R-21, R-22. [Primary sources](BIBLIOGRAPHY.md#p02).
- **Purpose, inputs, outputs and dependencies.** SQL and transactions → embedded database and query results; via SQLite native engine or Python sqlite3.
- **Rights and development activity.** Publisher dedicates core SQLite code to the public domain. Some auxiliary tools differ. No weights. Upstream master. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Local CPU and disk; profile locks, write concurrency and backups. WAL mode imposes deployment/filesystem constraints.
- **MenuAR integration, reuse and alternatives.** Compare experiment/catalog/audit metadata and migration scope. Keep large assets in managed storage and compare concurrency needs later.
- **Evidence and open questions.** Official source mirror and WAL manual. Verify foreign keys, access through server, recovery and whether use cases outgrow a single local writer.

## P03 MLflow Tracking

- **Trace.** Research & AI Platform, Master Control Center. R-19, R-21, R-23. [Primary sources](BIBLIOGRAPHY.md#p03).
- **Purpose, inputs, outputs and dependencies.** Run configs, metrics and artifact coordinates → tracked experiment evidence, search and reporting UI; Python service and storage backend.
- **Rights and development activity.** Apache-2.0 upstream. No model weights needed to log runs. Plugins and persisted artifacts have separate rights. Upstream master. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Tracking metadata can use local SQLite and CPU. Service and artifact storage overhead, maintenance and security configuration need testing.
- **MenuAR integration, reuse and alternatives.** Study versioned run IDs and evidence links. Compare a small first-party record set; decide at later stages whether integration adds value.
- **Evidence and open questions.** Official self-hosting docs. Avoid two canonical records. Check authentication, access to Locked Test data and restore before any shared deployment.

## P04 Vue

- **Trace.** Research & AI Platform, Restaurant Platform, Master Control Center. R-20, R-21. [Primary sources](BIBLIOGRAPHY.md#p04).
- **Purpose, inputs, outputs and dependencies.** HTML/JS components and API state → rendered controls and dashboards. Browser runtime and optional Node build tooling.
- **Rights and development activity.** MIT source. Third-party bundles, UI assets and example content are separate. No weights. Upstream main. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** UI on client CPU/graphics; build memory and asset payload are unknown. Avoid bundling device-only AR on unsupported clients.
- **MenuAR integration, reuse and alternatives.** Compare component reuse and controlled forms with lightweight HTML/CSS/JS from the Stage 01 baseline. Verify accessibility and loading.
- **Evidence and open questions.** Official guide and repo. Tool adoption and visual design remain prospective. Authorization still belongs on the server.

## P05 Segno

- **Trace.** Research & AI Platform, Restaurant Platform. R-11, R-20. [Primary sources](BIBLIOGRAPHY.md#p05).
- **Purpose, inputs, outputs and dependencies.** Versioned HTTPS landing URL or text → QR SVG/PNG, with Python API and optional rendering options.
- **Rights and development activity.** BSD-3-Clause. No weights. Verify optional adapters separately. Upstream master. Last reported push 2026-07-23 UTC, not archived.
- **Hardware and resource evidence.** Pure-Python QR generation suits a CPU fixture; camera scan behavior belongs to the device.
- **MenuAR integration, reuse and alternatives.** Study QR for every core result/AI level, and optionally for published menu links. Compare existing browser/service QR generators.
- **Evidence and open questions.** Official docs and releases. Verify stable result binding, expiry/revocation, contrast, scan tests and size at physical print.
