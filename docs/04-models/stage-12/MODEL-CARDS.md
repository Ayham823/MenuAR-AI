# Versioned model and technology cards

**Version 1.1 · model cutoff 2 December 2026 Asia/Jerusalem.** Cards A01–A17 reconcile the authority registry. B01–B15 add model, comparator and delivery alternatives. Source references point to exact commit evidence and receipt paths. K-series checkpoints are separate repository pins and file metadata. External benchmark observations belong to the cited authors. Empty or unknown figures are unresolved. Stage 12 ran no candidate inference or training. [Authority names](AUTHORITATIVE-CANDIDATES.md) · [Checkpoint inventory and rights](CHECKPOINTS-AND-RIGHTS.md) · [Evidence](SOURCE-EVIDENCE.md) · [Published benchmark matrix](PUBLISHED-BENCHMARKS.md)

## A01

**U²-Net · Qin et al. · Pattern Recognition 2020.** E01/E05 · T1/T2. U²-Net and compact U2NETP use nested residual U-blocks and supervised saliency side outputs. [U02 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u02)

**Inputs, outputs and limitations.** Single normalized RGB. Historical demo resizes to 320×320, returns resized binary/continuous saliency map. Preserve canvas mapping. Camera and scale are outside this model.

**Published evidence and data overlap.** Authors evaluate saliency on DUTS and other salient-object benchmarks, with better S-measure/F-measure than selected comparisons. These are not dish-component results. DUTS and derivative assets require disjointness and permissions checks.

**Checkpoint, inference and training.** Author asset names u2net.pth and u2netp.pth, reported 176.3 MB and 4.7 MB respectively. No verified immutable checkpoint digest or variant parameter count. Legacy PyTorch/OpenCV and BCE training script. CPU footprint and latency unmeasured.

**Rights, integration and alternatives.** Apache-2.0 source. Named weight asset and saliency dataset grants for intended use and derived training unresolved. Use compact saliency as an optional foreground baseline and FoodSAM for category-aware comparison. [Paper](https://arxiv.org/abs/2005.09007)

## A02

**SAM 3 · Meta FAIR · 2025 original, 3.1 alternate.** E01/E05 · T1/T7. Promptable image/video detector, segmenter and tracker with visual-language features and a mask predictor. [U31 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u31)

**Inputs, outputs and limitations.** RGB plus concepts or examples/boxes to masks, scores and tracks. Pinned processor has 1008 internal resolution default. No metric geometry. Record prompt, resize/crop and pixel mapping across frames.

**Published evidence and data overlap.** Original SAM 3 reports text-prompted instance segmentation cgF1 of 54.1 on SA-Co/Gold and 49.6 on SA-Co/Silver. The Silver MyFoodRepo-273 subdomain reports 53.0 cgF1. SA-Co/HQ training sources include MyFoodRepo-273 and MetaCLIP. Gold's Wiki-Food&Drink uses MetaCLIP imagery and is in-domain relative to SA-Co/HQ in the paper's ablation. These shared sources establish domain overlap. Exact image, dish and capture-session overlap with future MenuAR data is unresolved. The original SAM 3 results give no score for SAM 3.1 (K02). [Paper Tables 1, 25, 26 and 30](https://arxiv.org/html/2511.16719v1) · [Comparison conditions](PUBLISHED-BENCHMARKS.md)

**Checkpoint, inference and training.** Original K01 lists 859,922,360 F32 tensor values and a 3,439,938,512-byte safetensors file. SAM 3.1 K02 lists a separate 3,502,755,717-byte multiplex PT file with its serialized tensor count unresolved. Public metadata and raw checkpoint gating are recorded separately. Inspected docs specify PyTorch ≥2.7, CUDA 12.6+ and distributed training. Local CPU profile is unmeasured. [Catalogs](CHECKPOINTS-AND-RIGHTS.md)

**Rights, integration and alternatives.** Custom SAM agreement and checkpoint access controls. Review derivatives, training rights, usage limits, data and consent before a specific use. FoodSAM or lightweight reviewed masks are alternatives. [Author project](https://ai.meta.com/sam3/)

## A03

**MapAnything · Meta FAIR and collaborators · 2025–2026.** E02/E03/E04/E05 · T3/T5/T7. Single feed-forward transformer factors metric scene geometry with optional camera/pose/depth conditioning. [U08 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u08)

**Inputs, outputs and limitations.** RGB views with optional calibration, pose or depth to intrinsics, depths, poses, metric points and confidence. Preserve per-example input modality and native frame. No tested fixed view limit on local CPU. Author scaling example uses 140 GB GPU conditions.

**Published evidence and data overlap.** Authors compare camera pose, depth and metric reconstruction across indoor/outdoor datasets. Training sources and modality conditioning differ from food rescan. Track overlap and compare within identical observable-input strata.

**Checkpoint, inference and training.** K03 default and K04 Apache variants each list about 1.228B serialized tensors and a 4,914,062,480-byte F32 file. Python 3.12 docs, PyTorch/vision/numerics. Source exposes training and memory-efficient inference. CPU eligibility and performance open.

**Rights, integration and alternatives.** Apache-2.0 code, CC BY-NC 4.0 default weights, distinct Apache-2.0 card. Check external entities and separate variant performance before using either. Compare RGB-only Depth Pro/MoGe or calibration plus COLMAP. [Paper](https://arxiv.org/abs/2509.13414)

## A04

**VGGT · Meta FAIR · CVPR 2025.** E02/E03/E05 · T3/T7. Feed-forward visual geometry transformer with cameras, depth, point tracking and shared aggregation. [U30 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u30)

**Inputs, outputs and limitations.** RGB collection to OpenCV world-to-camera pose, intrinsics/depth/point maps and tracks. Demo resizes views, with 518-pixel processing path. Many-view claims are author workload dependent. Metric accuracy requires an independent reference.

**Published evidence and data overlap.** On 10 randomly drawn images per scene, the original VGGT reports camera pose AUC@30° of 85.3 on RealEstate10K and 88.2 on CO3Dv2. The bundle-adjusted variant reports 93.5 and 91.8. The paper reports no RealEstate10K training for the Table 1 methods, while VGGT explicitly trains on CO3Dv2 and other real/synthetic collections including ScanNet, Replica and DL3DV. CO3Dv2 is an in-domain pose result. Exact overlap with project dish/session groups is unresolved. Relative pose scores give no physical-scale evidence or performance result for K06. [CVPR paper §3.4 and Table 1](https://openaccess.thecvf.com/content/CVPR2025/papers/Wang_VGGT_Visual_Geometry_Grounded_Transformer_CVPR_2025_paper.pdf#page=5) · [Comparison conditions](PUBLISHED-BENCHMARKS.md)

**Checkpoint, inference and training.** K05 and K06 each list 1,256,537,516 F32 tensor values and a 5,026,367,224-byte safetensors file. LFS IDs, PT alternatives and weight terms are variant-specific. K06 raw files are gated. The inspected source historically pins Torch 2.3.1, contains CUDA dtype/memory assumptions and exposes a training folder. Local CPU fit is unmeasured. [Catalogs](CHECKPOINTS-AND-RIGHTS.md)

**Rights, integration and alternatives.** Custom VGGT code/AUP, original K05 weights CC BY-NC 4.0, separate K06 custom use rights/access. Track training and redistribution independently. Compare COLMAP or StreamVGGT for causal prefixes. [Paper](https://arxiv.org/abs/2503.11651)

## A05

**DUSt3R · Wang et al., NAVER · CVPR 2024.** E02/E03/E05 · T3/T7. Asymmetric CroCo pairwise vision transformer returns point maps and confidence, with optional global alignment for many views. [U29 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u29)

**Inputs, outputs and limitations.** Two resized RGB views to points represented in the first-view camera frame. ViT-L/512 DPT variant, many-view alignment needs pair graph and memory. Recover physical scale separately. Optimizer inputs can expect camera-to-world poses, so convert explicitly.

**Published evidence and data overlap.** Authors report pairwise/multiview pose and dense geometry performance on generic datasets. Training examples and camera sampling overlap are unresolved for food. Thin glossy and repetitive textures remain evaluation cases.

**Checkpoint, inference and training.** K07 571,171,208 F32 tensor values and 2,284,790,056 bytes safetensors. PyTorch, CroCo and native kernels optional/variant-specific. Released training and inference paths, CPU latency and pair memory unknown.

**Rights, integration and alternatives.** Source CC BY-NC-SA 4.0 with CroCo and other notices. Treat checkpoint reuse and derivatives under author terms and separately verify exact artifact notices. Compare classical descriptors or MASt3R. [Paper](https://arxiv.org/abs/2312.14132)

## A06

**MASt3R · Leroy et al., NAVER · ECCV 2024.** E02/E03/E05 · T3/T7. Extends DUSt3R point maps with dense local descriptors and reciprocal matching and a global alignment path. [U32 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u32)

**Inputs, outputs and limitations.** Pairs of resized RGB and optional multiple-view alignment to matches/point maps and confidence. Chosen 512 variant claims metric point-map regression. Confirm metric units, frame conversion and actual scale against independent food references.

**Published evidence and data overlap.** Authors report gains on correspondence/localization and multi-view reconstruction tasks, which differ from close-range food. Verify inherited dataset and descriptor training overlap.

**Checkpoint, inference and training.** K08 688,638,856 F32 tensor values and 2,754,661,648 bytes safetensors. Torch, DUSt3R/CroCo and matching/index dependencies. Training code exists, but realistic CPU and memory fit per pair graph are open.

**Rights, integration and alternatives.** CC BY-NC-SA 4.0 code, component notices and unresolved intended checkpoint/derivative grant. Compare COLMAP/feature matching, smaller queue or DUSt3R. [Paper](https://arxiv.org/abs/2406.09756)

## A07

**StreamVGGT · Zhuo et al. · 2025 preprint, ICLR 2026 per release.** E02/E03/E05 · T3/T7. Causal attention caches historical keys/values, with reference distillation from bidirectional VGGT. [U09 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u09)

**Inputs, outputs and limitations.** RGB sequence to per-view point/depth/camera observations with stored state. Pose code documents OpenCV world-to-camera. Version cache and limit retained window. Source training/evaluation sequence settings are not a local acceptable view limit.

**Published evidence and data overlap.** Author compares accuracy, temporal consistency, noise and interrupted-stream behavior on datasets including ETH3D/7-Scenes. Independent physical scale and food device shift are unverified. Check inherited VGGT overlap.

**Checkpoint, inference and training.** K09 1.257B F32 tensor values and 5,026,367,224-byte safetensors, alternate PTH separate. Python 3.11/Torch 2.3.1 and efficient attention in inspected source. Distributed training recipe. Cache growth and CPU fit open.

**Rights, integration and alternatives.** Source CC BY-NC-SA 4.0, K09 card CC BY-NC 4.0, verify notices and distillation/derivative terms. Compare explicit TSDF integration or Spann3R alongside batch VGGT. [Paper](https://arxiv.org/abs/2507.11539)

## A08

**Spann3R · Hengyi Wang et al. · 3DV 2025.** E02/E03/E05 · T3/T7. DUSt3R-derived point-map transformer queries external spatial memory to produce scene-global consistent point maps. [N01 new source](SOURCE-EVIDENCE.md#n01)

**Inputs, outputs and limitations.** Ordered or unordered RGB views with maintained memory and camera-estimation support for compatible modes. Published v1.01 trained on 10-frame sequences. Confirm native global axes, causal ordering and scale. Scene-global consistency does not certify metric scale.

**Published evidence and data overlap.** Author README reports Chamfer distance benchmarks, 15 training datasets for v1.01 including ScanNet, Co3D and OmniObject3D, and flags failure from its earlier Habitat data mix. Check overlap and state drift.

**Checkpoint, inference and training.** Named v1.01 release (25 February 2025) author Drive folder and inherited DUSt3R dependency. Immutable checkpoint digest/bytes/parameter count unknown. Torch 2.3.0/CUDA 11.8 recipe, train.py and demo. CPU fit unverified.

**Rights, integration and alternatives.** CC BY-NC-SA 4.0 source. Verify author checkpoint, inherited DUSt3R, all dataset and derivative terms separately. Try a bounded learned cache comparison or classical fusion. [Paper](https://arxiv.org/abs/2408.16061)

## A09

**MoGe-2 · Wang et al., Microsoft Research · 2025.** E02/E04/E05 · T3/T5/T7. Extends affine-invariant monocular point-map model with separate metric-scale estimation and sharpened data refinement. [U07 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u07)

**Inputs, outputs and limitations.** One RGB image and optional focal/FOV evidence to OpenCV-frame metric points, depth, relative-camera intrinsics, validity mask and normals for chosen variant. Preserve resize and depth conventions. Multi-view consistency requires additional fusion.

**Published evidence and data overlap.** Author reports metric-point and sharpness performance on NYUv2, ETH3D and related scenes. Mixed real and synthetic train data. Size, thin edges and foreground/background ambiguity may fail in food and need independent references.

**Checkpoint, inference and training.** K10 ViT-L normal card lists 1,323,815,904-byte model.pt. Authors list 326M for reviewed ViT-L variant; exact runtime footprint unmeasured. CUDA 13 wheel path at pinned source and optional inference modes. Full training reproducibility and WSL CPU fit open.

**Rights, integration and alternatives.** Reviewed MIT weight card, root has MIT/Apache material and separate assets. Parent variants retain distinct rights. Compare Depth Pro 2, known marker and a project-owned log-scale residual. [Paper](https://arxiv.org/abs/2507.02546)

## A10

**COLMAP · Schönberger, Frahm and contributors · CVPR 2016 lineage.** E02/E03/E04 · T3/T5/T6. Native incremental SfM and dense MVS pipeline with triangulation, matching and bundle adjustment. [U04 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u04)

**Inputs, outputs and limitations.** Overlapping images to camera intrinsics and world-to-camera extrinsics, sparse points and optionally dense assets. Hamilton quaternion, x-right/y-down/z-forward; explicit known-size reference for metric similarity. Resolution and view count affect feature and matching budget.

**Published evidence and data overlap.** Original SfM benchmarks and maintained format/docs support geometry tests. No pretrained overlap for classical path. Low texture, specular food or no baseline yields failure/incomplete model.

**Checkpoint, inference and training.** No checkpoint or parameter count for classical path. C++/Ceres, PyCOLMAP, CPU sparse SIFT/solver and separately qualified dense GPU path. Repo release 4.2.1 separate from inspected commit. No MenuAR timing.

**Rights, integration and alternatives.** Core BSD with separate native notices and inputs. Candidate sparse pose/control baseline, Open3D for bounded RGB-D or qualified learned depth for dense path. [Paper and docs](https://colmap.github.io/)

## A11

**Photogrammetry · Registered method family · classical comparison.** E02/E03/E04/E07 · T3/T5/T6. Calibrate optics, match or triangulate overlapping views, optimize poses and fuse with optional measured reference. [U03 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u03) · [U04 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u04) · [U05 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u05)

**Inputs, outputs and limitations.** RGB or eligible depth frames, intrinsics, known marker or trajectory to geometry and evidence. Camera orientation, depth units and data modality depend on implementation. Plan coherent multi-view floor, with count and rejection verified later.

**Published evidence and data overlap.** Papers report SfM, MVS and calibrated registration on multiple scene benchmarks. Results do not transfer to mutable, glossy or opaque food without trials. No learned training overlap on fixed classical workflow.

**Checkpoint, inference and training.** No universal version, weights, parameters or input resolution. Representative CPU sparse OpenCV/COLMAP and bounded Open3D depth fusion pins. Dense native alternatives and dependencies must qualify separately.

**Rights, integration and alternatives.** Per-component licenses plus capture/reference/dataset and derivative permissions. Design fixed reference-scale control with pose failures and checks. Alternate learned depth/hybrid candidate rather than swapping strata. [Reference comparator sources](../../01-research/stage-11/COMPARATOR-ASSESSMENT.md)

## A12

**Pixal3D · Tencent ARC and collaborators · SIGGRAPH 2026.** E03/E07 · T6/T7. Pixel features lifted into 3D with projection-aligned conditioning, flow generation, surface and PBR stages. [N02 new source](SOURCE-EVIDENCE.md#n02)

**Inputs, outputs and limitations.** Image to generated asset, with separate later multi-view weights and calibrated Blender/NeRF convention. Camera-to-world, world +Z, forward −Z, horizontal FOV in radians. README distinguishes 1536 standard and 1024 low-VRAM operating modes. These are pipeline settings rather than physical resolution/scale guarantees.

**Published evidence and data overlap.** Authors report better image-to-3D alignment/fidelity on their evaluation. Full pretraining overlap and food metric accuracy unresolved. Keep occluded completions inferred.

**Checkpoint, inference and training.** K11 mixed decoder and flow safetensors with separate single/multi-view variants. Aggregate repository weight bytes in metadata inventory, not minimum working set. No verified whole-pipeline parameter count. CUDA kernels and training recipes in source.

**Rights, integration and alternatives.** MIT code/card with inherited modules, base models and data terms separate. Consider hybrid appearance only subject to feasibility. Compare TRELLIS.2 or measured-only mesh. [Paper](https://arxiv.org/abs/2605.10922)

## A13

**TRELLIS.2 · Microsoft · 4B release, 2025.** E07 · T6/T7. O-Voxel sparse representation, VAE and flow-matching transformer for material and geometry. [U33 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u33)

**Inputs, outputs and limitations.** Single RGB or authorized shape/mesh condition to generated 3D/PBR. 512³–1536³ voxel grid settings. Coordinate/world-scale and hidden geometry need separate evidence.

**Published evidence and data overlap.** Author reports H100 inference about 3 s at 512³ and 17 s at 1024³. Creator fidelity benchmark or visually plausible result does not measure food dimensions, throughput on Iris Xe or AR scale. Audit data overlap.

**Checkpoint, inference and training.** K12 author 4B, multiple BF16/FP16 assets and variants, 16,237,464,946 listed weight bytes. Author minimum 24 GB NVIDIA and CUDA toolkit for extensions. Training source and data descriptions present. No approved CPU path.

**Rights, integration and alternatives.** MIT code/card. Code dependencies, overlaid HDRI and exact training and derivative terms still need checks. Candidate supporting visualization or materials, with measured-only fallback. [Paper](https://arxiv.org/abs/2512.14692)

## A14

**Hunyuan3D 2.1 · Tencent · 2025.** E07 · T6/T7. Image-to-shape diffusion transformer, separate PBR texture and rendering stack. [U34 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u34)

**Inputs, outputs and limitations.** RGB conditioning and optional mesh → inferred mesh and PBR assets, with GLB export. Coordinate orientation, bounds, material and resolution depend on pipeline stage. No direct metric measurement.

**Published evidence and data overlap.** Authors report shape/appearance improvements in their dataset and setup. Distillation/asset data overlap with real food independently unverified. Maintain measured/inferred separation.

**Checkpoint, inference and training.** K13 lists shape/texture and VAE checkpoints in CKPT, safetensors and BIN, 14,907,928,135 aggregate bytes. Integrated count unknown. Author reports 10/21/29 GB GPU memory for shape/texture/combined, Torch 2.5.1 CUDA 12.4. Training demo available.

**Rights, integration and alternatives.** Tencent custom agreement with territorial/use restrictions and explicit model-derivative terms, including particular distillation/output-based training. Review subcomponents and exact model card. No author performance applied to MenuAR. Compare measured-only or optional qualified Pixal3D. [Paper](https://arxiv.org/abs/2506.15442)

## A15

**NeRF · Mildenhall et al. · ECCV 2020 canonical exemplar.** E03/E07 · T6/T7. Per-scene implicit MLP from 3D location plus view direction to density and radiance, optimized by differentiable volume rendering. [N03 new source](SOURCE-EVIDENCE.md#n03)

**Inputs, outputs and limitations.** Posed RGB views and rays to novel images/implicit density. Blender and LLFF loaders have distinct conventions and normalized bounds. Camera-to-world Blender-style ray basis in canonical code. Renderer geometry is not a closed metric mesh.

**Published evidence and data overlap.** Author reports novel-view PSNR/SSIM and perceptual quality on synthetic/real captures. Per-scene optimization uses supplied images and views, so protect view splits and same-dish leakage.

**Checkpoint, inference and training.** Original author says about 5 MB MLP weights. Examples are per-scene, no canonical transferable checkpoint or one parameter total for all implementations. TensorFlow/legacy GPU environment. Training/inference path verified as text.

**Rights, integration and alternatives.** MIT canonical implementation. Per-scene images, examples, licenses and assets separate. Reference rendering comparator, not E04 measurement. Compare Gaussian or observed-surface fusion. [Paper](https://arxiv.org/abs/2003.08934)

## A16

**Gaussian Splatting · Kerbl et al. · SIGGRAPH 2023 canonical 3DGS exemplar.** E03/E05/E07 · T6/T7. Anisotropic Gaussians optimized per scene, with densification and visibility-aware splat rendering. [U18 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u18)

**Inputs, outputs and limitations.** Calibrated views or sparse COLMAP model to scene Gaussian parameters, views and rendering. Coordinate conventions and scene normalization affect scale. Presence of splats does not grant metric surface or volume evidence.

**Published evidence and data overlap.** Author reports ≥30 FPS novel-view rendering at 1080p in demonstrated settings. Per-scene image training has leakage risk across scene derivatives. Compare accuracy/completeness and mesh/scale separately.

**Checkpoint, inference and training.** Gaussians grow dynamically with scene. Author training reference 24 GB VRAM, CUDA rasterizer, PyTorch and native dependencies. Author example model bundle 14 GB across scenes, not a single checkpoint. No local run.

**Rights, integration and alternatives.** Canonical research/non-commercial license and submodule/sample terms separate. Study 2DGS/Open3D surface comparator or licensed equivalent, document geometry and evidence gaps. [Paper](https://arxiv.org/abs/2308.04079)

## A17

**Diffusion-3D · Registered method family · SyncDreamer exemplar.** E03/E07 · T6/T7. 3D-aware diffusion to synthesize consistent views, with optional learned renderer/mesh stage. No single family checkpoint. [U20 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u20)

**Inputs, outputs and limitations.** Single segmented RGB and conditioning such as camera elevation to inferred multi-view appearance. Fixed canonical conditioning is distinct from calibrated observed cameras and unknown true scale.

**Published evidence and data overlap.** SyncDreamer reports consistency/novel-view performance and geometry comparisons. Objaverse-like assets and dependent diffusion pretraining introduce overlap/rights questions. Generation may hallucinate hidden geometry.

**Checkpoint, inference and training.** Author syncdreamer-pretrain.ckpt named externally, exact immutable digest/variant parameter count unknown. Source reports A100 40 GB tested and legacy Torch/CUDA. Training source exists. Separate chosen weights required for any concrete variant.

**Rights, integration and alternatives.** MIT exemplar code while base diffusion, checkpoint, datasets and derivatives remain independent. Document synthesis as inferred and preserve measured-only fallback. [SyncDreamer paper](https://arxiv.org/abs/2309.03453)

## B01

**FoodSAM · Jiang and collaborators · 2023 preprint/IEEE TMM record.** E01/E05 · T1/T7. Author pipeline refines food-specific semantic masks using prompt-free SAM proposals, with independent detector and semantic backbones. [U01 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u01)

**Inputs, outputs and limitations.** RGB to FoodSeg103 labels, instance/panoptic proposals and confidence evidence. Preserve image transforms and source class IDs; camera/scale not applicable. Resolution and total proposals are stage dependent.

**Published evidence and data overlap.** Authors evaluate mIoU/related food segmentation metrics on FoodSeg103. A benchmark-trained backbone makes any same-dish reuse inadmissible as independent external testing. Unknown overlap for food beyond curated sets.

**Checkpoint, inference and training.** Pinned source and separate author weights/download references. Exact aggregate parameters, frozen checkpoint sizes and immutable revisions unresolved. Multi-library PyTorch stack; local CPU latency unknown.

**Rights, integration and alternatives.** Apache-2.0 root, vendored components, separate checkpoints/SAM and image annotation terms. Compare U²-Net foreground and SAM concepts with blinded masks. [Paper](https://arxiv.org/abs/2308.05938)

## B02

**PIQ BRISQUE · PIQ maintainers · v0.8.0 source lineage.** E01/E05 · T2/T7. Natural scene statistics and support vector regression for perceptual quality. [U38 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u38)

**Inputs, outputs and limitations.** Intensity-normalized grayscale or RGB tensors to a scalar with a defined range. Preserve raw image orientation and masking strategy. No camera or scale output.

**Published evidence and data overlap.** BRISQUE is originally evaluated on human-scored distortions. Train/weight corpus is not food gain and confidence validity requires independent test cases.

**Checkpoint, inference and training.** Torch/TorchVision and external SVM coefficients called by the implementation. Exact artifact size/digest and data terms not verified. CPU feature path a candidate; record file/memory budget later.

**Rights, integration and alternatives.** Apache-2.0 package with separate coefficient license unresolved. Start with explicit blur, exposure, angle and overlap feature controls. [BRISQUE paper](https://pubmed.ncbi.nlm.nih.gov/22910118/)

## B03

**Depth Pro · Apple · ICLR 2025.** E02/E04/E05 · T3/T5/T7. Multiscale ViT with depth decoder and focal estimation. [U06 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u06)

**Inputs, outputs and limitations.** Single image plus optional focal input to per-pixel estimated axial metric depth and focal pixels. Preserve crop/rescale/principal point. One-view prior with no pose or cross-view assurance.

**Published evidence and data overlap.** Author reports 2.25 MP output in 0.3 s on reference GPU and compares boundary/depth metrics on general imagery. Real/synthetic pretraining and out-of-domain behavior create overlap and transfer checks.

**Checkpoint, inference and training.** Named depth_pro.pt in pinned source, no verified content identifier, size or total parameter count for exact file. PyTorch, TIMM and CPU path. Inference public, training reproduction incomplete at pin.

**Rights, integration and alternatives.** Apple sample software grant, checkpoint/download and training/derivative scope require separate review. Compare small Depth Pro 2 or MoGe and explicit scale calibration. [Paper](https://arxiv.org/abs/2410.02073)

## B04

**Depth Pro 2 · Apple · November 2026 release.** E02/E03/E04/E05 · T3/T5/T7. Temporal monocular depth inference for stills or video. Comparison depends on per-frame versus joint processing. [N04 new source](SOURCE-EVIDENCE.md#n04)

**Inputs, outputs and limitations.** RGB frames and optional focal pixels → input-resolution axial depth in metres and focal estimate. Video uses jointly processed frames. Causal T4 or E03 use must prove accepted-prefix-only evaluation or use the separately evaluated per-image mode.

**Published evidence and data overlap.** The paper separates zero-shot still-image and joint-video accuracy, and evaluates ground-truth versus predicted focal length separately. On full DIODE validation in still mode, δ1 is 56.4% for S and 69.2% for H+ with predicted focal length. The paper separately reports boundary sharpness and temporal consistency. Focal-scale errors, sky/infinity and out-of-domain shifts remain limitations. Full training/evaluation reproduction is unavailable at the inspected source pin. Overlap with future MenuAR dish/session groups is unresolved. [Author paper Tables 14–17](https://arxiv.org/html/2611.26603v1) · [Comparison conditions](PUBLISHED-BENCHMARKS.md)

**Checkpoint, inference and training.** Apple's approximate parameter counts and PT download examples are S 24M / 97 MB, B 97M / 386 MB, L 334M / 1.3 GB and H+ 872M / 3.5 GB. H+ is the model label and the repository ID ends in `DepthPro2-H`. The model counts exclude the separate shared focal estimator (23.5M, approximately 94 MB). Apple documents CPU inference in float32 and a Python `precision=torch.float32` option. A known horizontal focal length `f_px` in input-frame pixels skips the estimator. Source distinguishes buffered clips, unbuffered live processing and still images. Candidate-specific CPU runtime and peak memory remain unmeasured. [Pinned README and CPU precision](https://github.com/apple-aiml-research/ml-depth-pro-2/blob/aa389cbb0b74341664ed663a0966c859905cd6c0/README.md#choosing-settings) · [K14 and K16–K20, catalog counts and formats](CHECKPOINTS-AND-RIGHTS.md#depth-pro-2-family-and-variants)

**Rights, integration and alternatives.** The separate Apple model license limits the model and model derivatives to research purposes, excludes product development and imposes permanent deletion of every covered copy after termination. Substantive reuse and retention are pending rights/custody review. Keep this family reference-only pending compatible terms and use an independently cleared alternative if the license conflicts with the intended work or archival obligations. Original Depth Pro, MoGe and known-scale controls retain separate eligibility checks. [Exact terms and archive implications](CHECKPOINTS-AND-RIGHTS.md#apple-depth-pro-2-model-license)

## B05

**Open3D RGB-D fusion · Open3D contributors · v0.20 lineage.** E02/E03/E04/E05/E07 · T3/T5/T6/T7. TSDF integration and surface extraction, supported by explicit registration tools. [U05 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u05)

**Inputs, outputs and limitations.** RGB-D/pinhole intrinsics and pose → revisable scene volume, mesh and point cloud. Confirm depth unit and convert camera-to-world to integration extrinsics as in the example. Bounds/voxel resolution and depth evidence determine memory and quality.

**Published evidence and data overlap.** Framework examples and integration tests are software evidence. Depth uncertainty, reflections, saturation and old pose revisions can affect surface reconstruction.

**Checkpoint, inference and training.** No pretrained model or parameter count for CPU path. C++/Open3D/Python build, separate Linux CPU wheel. Windows and WSL package support verify later. Bound voxels and session state.

**Rights, integration and alternatives.** MIT code, separate sample data and sensors. Useful observed-depth baseline and fallback while learned recurrent state is unqualified. [Official Open3D repository](https://github.com/isl-org/Open3D)

## B06

**GenNBV · Chen et al. · CVPR 2024.** E06 · T4. GPU simulator RL policy with geometric, semantic and motion/state history features. [U12 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u12)

**Inputs, outputs and limitations.** Observable partial state → 5-DoF agent action in author environment. Need explicit actionable handheld pose mapping, native units and no future pixels. Replay components and pose constraints distinct from paper simulator.

**Published evidence and data overlap.** Author reports improved scene coverage and held-out environment evaluation. Dataset includes simulated indoor scenes, not matched food, capture ergonomics or metric truth. Check training-state privilege and overlap.

**Checkpoint, inference and training.** Pinned source. No approved exact checkpoint file/size/parameter count. Ubuntu 20.04/CUDA 11.7 simulator and roughly 25 GB VRAM author setup for standard training/evaluation. Policy-only adapter fit unresolved.

**Rights, integration and alternatives.** BSD-style source with simulator/NVIDIA/asset and checkpoint terms separately. Compare compatible transfer only, or use task-specific Bayesian and matched small learnt fallback. [Paper](https://arxiv.org/abs/2402.16174)

## B07

**Bayesian task-specific NBV · Zhu, Sellán and Terenin · SIGGRAPH 2026 author release.** E05/E06 · T4/T7. Posterior surface sampling, expected task-specific utility and prospective camera choice. [U13 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u13)

**Inputs, outputs and limitations.** Partial observable cloud and eligible candidate poses → estimated reduction in task loss. Native simulator can read meshes for reference experiments. Expose only learned posterior/accepted prefix at inference; record modality and metric frame.

**Published evidence and data overlap.** Authors demonstrate task-conditioned selection. Simulator geometry and classification/scanning benchmarks do not establish food generalization. Use matched candidate envelope and independent scoring.

**Checkpoint, inference and training.** No single generic model/weight count. Pinned Torch/PyTorch3D sources, optional CPU fallback per author but CUDA defaults and posterior/renderer cost unmeasured. Domain-adaptation requirements open.

**Rights, integration and alternatives.** MIT source, separate mesh/checkpoint and library terms. Use a projected bounded task scorer or report fallback if implementation fidelity/CPU budget fails. [Paper](https://arxiv.org/abs/2605.05095)

## B08

**GO-PRE · Song et al. · ICML 2026.** E06/E07 · T4/T6. Expected entropy reduction over downstream renderer target poses instead of broad information gain. [X04 public reference](../../01-research/stage-11/PROJECT-REGISTRY.md#publication-and-product-references)

**Inputs, outputs and limitations.** Reconstruction prefix and declared candidate/target poses to acquisition ranking. Inputs cannot include unseen target RGB. Scope units/renderer conditioned to same measured state.

**Published evidence and data overlap.** Authors report active reconstruction and predictive uncertainty improvements in their evaluation. No direct food dimension evidence. Generalization and opportunity cost under equal wall time remain open.

**Checkpoint, inference and training.** Publisher method only in prior verified scope. No inspected code, immutable checkpoint, weight size, training artifact or memory/latency proof. Requires predictive renderer; possible reimplementation only under later budget.

**Rights, integration and alternatives.** No source/weight/dataset clearance identified. Keep as strong methodological option, compare independent uncertainty and coverage variants with mismatch disclosure. [Proceedings](https://proceedings.mlr.press/v306/song26k.html)

## B09

**SCONE and MACARONS · Guédon et al. · NeurIPS 2022 and CVPR 2023.** E03/E05/E06 · T4/T7. SCONE uses occupancy and visibility to estimate added coverage. MACARONS extends to RGB and online self-supervision. [U14 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u14) · [U15 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u15)

**Inputs, outputs and limitations.** Partial depth-derived or RGB-derived state to expected surface coverage and pose. Normalize coordinates, camera support and depth confidence. Do not infer physical scale from occupancy.

**Published evidence and data overlap.** Authors show scene/shape coverage improvements in respective setups. Verify ShapeNet/scene training group and sensor mismatch. Real-time online adaptation changes compute and input fairness.

**Checkpoint, inference and training.** Exact library pins in Stage 11, no verified portable compatible checkpoint and working set. Torch stacks and legacy environments. Separate pretraining and view scoring.

**Rights, integration and alternatives.** SCONE MIT code, MACARONS reuse grant unresolved. Separate checkpoint/data rights. Adapt independent coverage features or CPU scalar model if necessary. [SCONE](https://arxiv.org/abs/2208.10449) · [MACARONS](https://anttwo.github.io/MACARONS/)

## B10

**Size Matters · Vinod et al. · 2026 food-scale paper.** E04 · T5. Learns a food real-scale correction from monocular evidence. [U41 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u41)

**Inputs, outputs and limitations.** RGB food evidence to estimated physical-sized reconstruction and volume. Code-level input and unit details unavailable in inspected revision. Keep runtime cue versus independent reference roles.

**Published evidence and data overlap.** Author reports nearly 30% reduction in mean absolute volume-estimation error across the tested food datasets. Review reference protocol and overlap before interpreting. No external replication here.

**Checkpoint, inference and training.** Author-linked GitLab pin contained generic README only. No exact weights, parameter count, sizes, viable execution/training route or license for source verified.

**Rights, integration and alternatives.** Research-only comparator lead with no verified implementation grant. Compare independent small residual or reference-only/multi-source fusion with explicit data rights. [Paper](https://arxiv.org/abs/2601.20051)

## B11

**2D Gaussian Splatting · Huang et al. · SIGGRAPH 2024.** E03/E05/E07 · T6/T7. Oriented surfels and differentiable rasterization yield rendering/depth suitable for mesh extraction. [U19 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u19)

**Inputs, outputs and limitations.** Posed image sets to surfels and depth/mesh. Normalize scene scale and preserve camera conventions. Mesh holes/closure and surface agreement require separate scoring.

**Published evidence and data overlap.** Author evaluates geometry and novel view image metrics on general benchmarks. Per-scene fitting requires strict held-out views and dish lineage. No quality claim on food.

**Checkpoint, inference and training.** Torch/CUDA rasterizer plus Open3D extraction. Per-scene artifact and variable element count. No scoped weight identity or CPU readiness.

**Rights, integration and alternatives.** Research/non-commercial upstream terms and separate native dependencies. Compare bounded TSDF and observed-only mesh, score appearance separate from geometry. [Paper](https://arxiv.org/abs/2403.17888)

## B12

**Qwen3-VL-2B-Instruct · Qwen team, Alibaba · October 2025.** E01/E05/E06 advisory · T1/T7. Multimodal instruction model with visual encoder and language decoder. [N05 new source](SOURCE-EVIDENCE.md#n05)

**Inputs, outputs and limitations.** Image/video and text to text/advice, not measurements. Token and image budget, prompt/processor version and source views govern output. Store auxiliary advice distinct from decision evidence.

**Published evidence and data overlap.** Author reports general vision-language benchmarks. No physical reconstruction/scale, culinary identification or missing-view truth established. Unknown overlap and hallucinated semantics require review.

**Checkpoint, inference and training.** K15 2.1275B BF16 serialized tensor values, 4,255,140,312-byte safetensors. Transformers/PyTorch runtime, compatible attention/operator and memory require qualification. Training recipe source exists.

**Rights, integration and alternatives.** Apache-2.0 named source/card. Separate data and any output/derivative conditions. Optional local advisory comparison only after rights and scope review, no GPT/Claude integration. [Model card](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct)

## B13

**Mesh, UV and PBR workflow · Blender, xatlas and Khronos glTF Blender I/O · pinned components.** E07 · T6. CPU-capable geometry authoring, seam packing, baking/export and PBR handling. [U21 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u21) · [U22 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u22) · [U37 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u37)

**Inputs, outputs and limitations.** Frame-aligned meshes/UV/materials to explicit metric export metadata. Blender Z-up to intended glTF basis, linear units, texture color/roughness and seam provenance. Resolution/mesh bounds measured later.

**Published evidence and data overlap.** Exact source tests and docs establish interfaces. Export integrity, topology and accuracy still need independent measurements. No model training dataset.

**Checkpoint, inference and training.** No weights or parameter count. C++/Python/Blender API with compatibility by component and host. Runtime and peak mesh/texture footprint unresolved.

**Rights, integration and alternatives.** GPL Blender, MIT xatlas and Apache-2.0 exporter root. Check assets, notices, output reuse and version compatibility separately. CPU reference path alongside licensed learned material alternatives.

## B14

**True-Scale AR validation and viewing · Khronos, Google, Apple and W3C · pinned tools and official specs.** E08 · T6/T7. Read-only export validation and native/web preview with explicit fallback. [U26 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u26) · [U27 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u27) · [X09 public reference](../../01-research/stage-11/PROJECT-REGISTRY.md#publication-and-product-references)

**Inputs, outputs and limitations.** GLB/glTF metres and USDZ delivery scale checked under known device placement. Web/Scene Viewer/Quick Look preserve intended units where eligible. Record client rescale configuration, device support and physical comparison.

**Published evidence and data overlap.** Specs and test source assess format behaviors. They cannot certify stable placement, drift or dimensions. Use independent physical article under device validation protocol.

**Checkpoint, inference and training.** No model weights. Dart, JavaScript and OS/device-dependent implementation. Artifact size, memory and supported extensions need future QA.

**Rights, integration and alternatives.** Apache-2.0 inspected tooling, native platform and asset terms separate. Use 3D fallback on unsupported devices. [Format and device specs](../../01-research/stage-10/BIBLIOGRAPHY.md#technical-specifications)

## B15

**Training and model improvement primitives · Class-balanced loss, TorchMetrics and Avalanche · pinned utilities.** E05/E06 support · T7/T8. Effective-number weighting, calibrated metrics, split-controlled replay and reporting. [U23 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u23) · [U24 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u24) · [U25 Stage 11 source](../../01-research/stage-11/SOURCE-ASSESSMENT.md#u25)

**Inputs, outputs and limitations.** Labels, logits/score arrays and governed approved training groups to scalar metrics or replay batches. Keep metric units/coverage, input masking, group boundaries and checkpoint lineage.

**Published evidence and data overlap.** Upstream studies use classification/continual suites and implementation tests. They do not establish FAAR lift on food gain or scale. Monitor per-group forgetting and calibration under matched capacity.

**Checkpoint, inference and training.** No checkpoint needed for reference-only arithmetic. Legacy TensorFlow example and PyTorch metric/replay alternatives. Evaluate tiny isolated primitives and avoid redundant registry.

**Rights, integration and alternatives.** MIT or Apache component code, dataset and coefficient terms separate. Prefer project-owned simple controlled weighting and bounded replay where feasible. [RDLS design](../../06-training/RESULT-DRIVEN-LEARNING.md)
