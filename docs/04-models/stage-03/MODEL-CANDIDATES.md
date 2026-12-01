# Stage 03 model candidates

These dossiers distinguish code rights, weights, third-party components and data. Each maps to the [Stage 01 requirements](../../00-project/stage-01/01.02-REQUIREMENTS.md) and [engine comparison](../../01-research/stage-03/COMPARISON-MATRICES.md). The sources include author documentation and model cards where available. Project runtime and food-domain performance remain unknown. Final decisions belong to Stage 16 and Gate 01.

## M01 U²-Net and U2NETP

- **Trace.** E01. R-03, R-04. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m01).
- **Purpose, inputs, outputs and dependencies.** RGB image → foreground saliency map. PyTorch, preprocessing and mask thresholding. The small U2NETP is still class-agnostic.
- **Rights and development activity.** Repository Apache-2.0. The author links externally hosted checkpoints. Confirm the exact checkpoint's grant and provenance before use or redistribution. Upstream master. Last reported push 2024-06-26 UTC, not archived.
- **Hardware and resource evidence.** Author paper reports approximately 4.7 MB for the small model. This is file size. CPU trial candidate with small images; host RSS and latency unknown.
- **MenuAR integration, reuse and alternatives.** Reuse separately reviewed preprocessing and mask postprocessing. Compare human masks, OpenCV C01 and promptable M02.
- **Evidence and open questions.** Paper and author code exist. Check food/background failures, license of the selected file, masks for individual ingredients and Python 3.12 compatibility.

## M02 SAM 3

- **Trace.** E01, E05. R-03, R-04, R-08. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m02).
- **Purpose, inputs, outputs and dependencies.** RGB images or video plus text, visual exemplars or spatial prompts → instance masks, scores and video tracks. PyTorch/torchvision and upstream CUDA kernels.
- **Rights and development activity.** Custom SAM License. The official card gates files and requires acceptance. Review use, attribution and redistribution terms for the chosen revision separately. Upstream main. Last reported push 2026-11-17 UTC, not archived.
- **Hardware and resource evidence.** Upstream setup specifies a CUDA-capable GPU and CUDA 12.6 or newer. No usable Iris Xe/no-CUDA path or minimum VRAM established here.
- **MenuAR integration, reuse and alternatives.** Study concept prompts, track IDs and mask-score handling. Compare M01 with supervised human corrections and independent component masks.
- **Evidence and open questions.** Author paper, repository and gated card. Gating, food-component accuracy, score calibration and current runtime compatibility remain open.

## M03 VGGT

- **Trace.** E02, E03, E05. R-05, R-06, R-08, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m03).
- **Purpose, inputs, outputs and dependencies.** Single or multiple RGB views → intrinsics, extrinsics, depth, point maps and point tracks. PyTorch; optional COLMAP and gsplat tooling.
- **Rights and development activity.** Current repo uses custom VGGT terms. The original VGGT-1B checkpoint remains noncommercial. The separately gated VGGT-1B-Commercial card has custom terms and a military-use exclusion. Upstream main. Last reported push 2026-05-19 UTC, not archived.
- **Hardware and resource evidence.** Examples use CUDA mixed precision. Peak RAM/VRAM depends on images and implementation path. CPU compatibility and local fit remain unverified.
- **MenuAR integration, reuse and alternatives.** Study model-to-COLMAP exports, pose convention adapters and confidence visualization. Compare C02 or M04 using identical inputs.
- **Evidence and open questions.** Peer-reviewed paper and owner docs. Check selected checkpoint conditions, frame handedness, metric registration, small-batch RAM and environment dependencies.

## M04 MapAnything

- **Trace.** E02, E03, E04. R-05, R-06, R-07, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m04).
- **Purpose, inputs, outputs and dependencies.** RGB sequences with optional intrinsics, depth or poses → metric geometry, camera estimates and confidence-related outputs. PyTorch and author geometry utilities.
- **Rights and development activity.** Apache-2.0 code. The default checkpoint is CC BY-NC 4.0. The owner publishes a separate Apache-2.0 checkpoint. Record the exact variant and audit ancillary assets. Upstream main. Last reported push 2026-08-07 UTC, not archived.
- **Hardware and resource evidence.** README shows a CPU fallback and memory-efficient inference settings. Neither documents a workable workload for the 16 GB host. Size-dependent memory and latency are unknown here.
- **MenuAR integration, reuse and alternatives.** Study modality masks, explicit predicted metric units and export adapters. Compare C02+C01 and single-image M08 priors against independent measurements.
- **Evidence and open questions.** Author paper and cards. Determine whether metric errors remain calibrated for close-up food, mixed devices and absent side information.

## M05 DUSt3R

- **Trace.** E02, E03. R-05, R-06, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m05).
- **Purpose, inputs, outputs and dependencies.** Paired RGB views → aligned point maps and confidences, with global alignment for larger sets. PyTorch, CroCo and optional compiled kernels.
- **Rights and development activity.** CC BY-NC-SA 4.0 code and checkpoint conditions. The maintainer also points to training-data and base-checkpoint terms. Research-only candidate pending rights review. Upstream main. Last reported push 2025-09-24 UTC, not archived.
- **Hardware and resource evidence.** Official setup uses CUDA. CPU fallback, peak memory, image-pair scheduling and compiled dependency support are unverified on this host.
- **MenuAR integration, reuse and alternatives.** Study correspondence/point-map interface and common-frame alignment. Compare C02 feature pairs and M06 dense matching.
- **Evidence and open questions.** Peer-reviewed paper and author repo. Establish whether confidence translates to masks for glossy food or usable multiple-view reconstruction.

## M06 MASt3R

- **Trace.** E02, E03. R-05, R-06, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m06).
- **Purpose, inputs, outputs and dependencies.** RGB view pairs → dense descriptors, 3D-aware matches and point maps, with upstream multi-view alignment utilities. PyTorch, DUSt3R/CroCo dependencies.
- **Rights and development activity.** CC BY-NC-SA 4.0. Review model artifacts, upstream DUSt3R/CroCo, data and notices separately. Commercial incorporation is parked. Upstream main. Last reported push 2025-06-30 UTC, not archived.
- **Hardware and resource evidence.** Documented setup is CUDA-oriented. CPU latency, VRAM floor and Python 3.12 compatibility are unverified.
- **MenuAR integration, reuse and alternatives.** Study reciprocal matching and confidence-weighted pairing. Compare M05 and C02 with controlled point/match evidence.
- **Evidence and open questions.** Author paper and code. Check repeated textures, illumination, overlapping pairs, runtime extensions and negative matching cases.

## M07 StreamVGGT

- **Trace.** E02, E03, E05. R-05, R-06, R-08, R-24. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m07).
- **Purpose, inputs, outputs and dependencies.** Ordered RGB frames plus retained model state → incremental geometry/camera outputs and visualization exports. PyTorch, OpenCV and upstream geometry utilities.
- **Rights and development activity.** Author-linked checkpoint card declares CC BY-NC 4.0. Verify the source license at the exact commit and upstream terms before code reuse; a checkpoint card does not settle those rights. Upstream main. Last reported push 2025-10-27 UTC, not archived.
- **Hardware and resource evidence.** Demo contains a CPU device branch. It does not establish compatibility or responsiveness on Iris Xe. Cache growth and long-session memory are unknown.
- **MenuAR integration, reuse and alternatives.** Study causal state, reset/recovery and before/after evidence. Compare C03 with independent depth/poses or compare M03 repeated batch runs.
- **Evidence and open questions.** Author preprint, code and linked card. Check state resets, order sensitivity, failure recovery and whether source rights cover the intended integration.

## M08 MoGe-2

- **Trace.** E04, E02. R-05, R-07, R-17. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m08).
- **Purpose, inputs, outputs and dependencies.** Single RGB frame → predicted metric depth/point map, mask and camera-related quantities, with optional normals depending on checkpoint. PyTorch vision backbone and geometry helpers.
- **Rights and development activity.** The repository license begins with an MIT grant and also contains Apache terms. The reviewed MoGe-2 ViT-L normal card declares MIT. Audit the exact files, variant, notices and dependencies. Upstream main. Last reported push 2026-11-14 UTC, not archived.
- **Hardware and resource evidence.** Official table lists a 326M-parameter ViT-L variant. Parameter count is neither working memory nor benchmark evidence. CPU reduced-image inference and usable latency are open.
- **MenuAR integration, reuse and alternatives.** Study learned metric scale as a prior. Compare known-size marker C01 and device-based D03. Log uncertainty and allow abstention when evidence disagrees.
- **Evidence and open questions.** Author preprint, code and model card. Establish independent scale/volume error on food, resolution effects and device shift before any true-scale claim.

## M09 3D Gaussian Splatting reference implementation

- **Trace.** E03, E07. R-06, R-10, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m09).
- **Purpose, inputs, outputs and dependencies.** Calibrated views in COLMAP or supported synthetic form → optimized scene splats and rendered views. PyTorch and CUDA rasterization extensions; native viewer has separate dependencies.
- **Rights and development activity.** Inria GraphDeco reference license limits research/evaluation to noncommercial use. Audit submodules, assets and any alternate implementation before reuse. Upstream main. Last reported push 2025-10-17 UTC, not archived.
- **Hardware and resource evidence.** Author README lists a CUDA-ready GPU and 24 GB VRAM for training at paper evaluation quality, with a separate viewer profile. Neither is the project's hardware.
- **MenuAR integration, reuse and alternatives.** Study visual reconstruction comparators and pose/PLY interfaces. Compare C03 geometry and C09 meshes; a splat scene requires explicit export conversion and independent geometry validation.
- **Evidence and open questions.** Author paper and reproducible instructions are available. Check material quality, occlusion, metric consistency and mesh/AR conversion without implying they follow from rendering scores.

## M10 TRELLIS.2

- **Trace.** E07. R-10, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m10).
- **Purpose, inputs, outputs and dependencies.** Conditioning RGB image → structured 3D representation and textured/PBR mesh. PyTorch, CUDA extensions and the author's mesh export tools.
- **Rights and development activity.** Repository MIT and published 4B card identifies MIT. Bundled/pretrained dependencies and embedded assets require a separate review. Upstream main. Last reported push 2026-07-10 UTC, not archived.
- **Hardware and resource evidence.** Upstream specifies NVIDIA GPU with at least 24 GB and notes A100/H100 verification. Requires CUDA build dependencies. Off-host study candidate.
- **MenuAR integration, reuse and alternatives.** Study GLB export, material layout and remeshing. Compare C09 geometry-derived export and M11 only under accessible and permitted infrastructure.
- **Evidence and open questions.** Author code/paper/card. Image-conditioned completion can invent hidden surfaces. Need an independent resemblance metric and observed-vs-inferred labeling.

## M11 Hunyuan3D 2.1

- **Trace.** E07. R-10, R-13. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#m11).
- **Purpose, inputs, outputs and dependencies.** Image conditioning → shape generation, then texture generation and PBR mesh assets. PyTorch/CUDA, compiled rendering and a separate super-resolution dependency.
- **Rights and development activity.** Tencent community agreement covers code and weights, with territory and redistribution notice conditions. The notice lists separately licensed third-party components. Upstream main. Last reported push 2025-10-17 UTC, not archived.
- **Hardware and resource evidence.** Upstream lists 10 GB VRAM for shape, 21 GB for texture and 29 GB for both. Documented setup uses CUDA. Off-host study candidate.
- **MenuAR integration, reuse and alternatives.** Study separation of shape, textures and material checks. Compare measured mesh and bake pipeline C09 and M10 generation in a later approved study.
- **Evidence and open questions.** Owner report/code/notices. Check jurisdiction and artifact use, training dependencies, invented regions and whether output passes known dimensional constraints.
