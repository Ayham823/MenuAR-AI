# Pinned source architecture assessments

**Evidence date** 2 December 2026. Read-only source and documentation inspection. Source tests, build files and workflow definitions describe upstream intent and implementation. No upstream project was run. [Registry](PROJECT-REGISTRY.md) · [Dependency and build evidence](DEPENDENCY-COMPATIBILITY.md) · [Rights](LICENSE-AND-RIGHTS.md)

## U01

**FoodSAM · E01/E05 · Adapter candidate.** FoodSAM/semantic.py orchestrates semantic prediction, SAM proposals and mask refinement. enhance_semantic_masks.py assigns semantic categories to proposals and merges them. evaluate_foodseg103.py implements overlap and aggregate metrics. [FoodSAM/semantic.py](https://github.com/jamesjg/FoodSAM/blob/e35c1220b8ce1a39631f93c47ba33a15fcbb554f/FoodSAM/semantic.py) · [FoodSAM/FoodSAM_tools/enhance_semantic_masks.py](https://github.com/jamesjg/FoodSAM/blob/e35c1220b8ce1a39631f93c47ba33a15fcbb554f/FoodSAM/FoodSAM_tools/enhance_semantic_masks.py) · [FoodSAM/FoodSAM_tools/evaluate_foodseg103.py](https://github.com/jamesjg/FoodSAM/blob/e35c1220b8ce1a39631f93c47ba33a15fcbb554f/FoodSAM/FoodSAM_tools/evaluate_foodseg103.py) · [installation.md](https://github.com/jamesjg/FoodSAM/blob/e35c1220b8ce1a39631f93c47ba33a15fcbb554f/installation.md) · [README.md](https://github.com/jamesjg/FoodSAM/blob/e35c1220b8ce1a39631f93c47ba33a15fcbb554f/README.md)

**Inputs, outputs and conventions.** Food RGB and class vocabulary to pixel labels and optional instance proposals. Preserve class/ignore IDs and resize mapping. No physical camera or units.

## U02

**U²-Net · E01/E05 · Fine-tuning candidate.** Nested residual U blocks and multi-output saliency segmentation in model/u2net.py. u2net_train.py fuses binary cross-entropy across side outputs. u2net_test.py normalizes masks for inference. [u2net_test.py](https://github.com/xuebinqin/U-2-Net/blob/ac7e1c817ecab7c7dff5ce6b1abba61cd213ff29/u2net_test.py) · [u2net_train.py](https://github.com/xuebinqin/U-2-Net/blob/ac7e1c817ecab7c7dff5ce6b1abba61cd213ff29/u2net_train.py) · [model/u2net.py](https://github.com/xuebinqin/U-2-Net/blob/ac7e1c817ecab7c7dff5ce6b1abba61cd213ff29/model/u2net.py) · [data_loader.py](https://github.com/xuebinqin/U-2-Net/blob/ac7e1c817ecab7c7dff5ce6b1abba61cd213ff29/data_loader.py) · [README.md](https://github.com/xuebinqin/U-2-Net/blob/ac7e1c817ecab7c7dff5ce6b1abba61cd213ff29/README.md)

**Inputs, outputs and conventions.** RGB image to saliency mask. Inputs/outputs follow image pixels and normalized scores. Saliency does not identify food classes.

## U03

**OpenCV · E01/E02/E04 · Direct reuse candidate.** ArUco detection and solvePnP live in objdetect and geometry. The Laplacian example illustrates an image-quality primitive. Camera calibration test source and 5.x workflow were inspected. [modules/objdetect/src/aruco/aruco_detector.cpp](https://github.com/opencv/opencv/blob/6adbf18e1bd7135c3a68e81777f59478a59bdc08/modules/objdetect/src/aruco/aruco_detector.cpp) · [modules/geometry/src/solvepnp.cpp](https://github.com/opencv/opencv/blob/6adbf18e1bd7135c3a68e81777f59478a59bdc08/modules/geometry/src/solvepnp.cpp) · [samples/python/snippets/laplace.py](https://github.com/opencv/opencv/blob/6adbf18e1bd7135c3a68e81777f59478a59bdc08/samples/python/snippets/laplace.py) · [modules/calib/test/test_cameracalibration.cpp](https://github.com/opencv/opencv/blob/6adbf18e1bd7135c3a68e81777f59478a59bdc08/modules/calib/test/test_cameracalibration.cpp) · [README.md](https://github.com/opencv/opencv/blob/6adbf18e1bd7135c3a68e81777f59478a59bdc08/README.md)

**Inputs, outputs and conventions.** Board object coordinates, intrinsics and image points to rotation/translation. PnP uses object/world to camera. Translation units follow board coordinates. Blur feature is image-domain.

## U04

**COLMAP · E02/E03/E04 · Adapter candidate.** CLI exposes feature, matching, sparse mapping and dense reconstruction. IncrementalMapper, pose math and PatchMatch are separate source boundaries. File-format documentation defines camera and image records. [doc/cli.rst](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/doc/cli.rst) · [doc/faq.rst](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/doc/faq.rst) · [doc/format.rst](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/doc/format.rst) · [src/colmap/sfm/incremental_mapper.h](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/src/colmap/sfm/incremental_mapper.h) · [src/colmap/mvs/patch_match.cc](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/src/colmap/mvs/patch_match.cc) · [README.md](https://github.com/colmap/colmap/blob/5b620c8d0fe2927a5840ff2b8207e67cc07f1eab/README.md)

**Inputs, outputs and conventions.** Overlapping views to calibrated camera models and sparse/dense assets. Image pose is world to camera with Hamilton quaternion. Monocular SfM scale is unconstrained without a reference.

## U05

**Open3D · E02/E03/E05/E07 · Direct reuse candidate.** ScalableTSDFVolume integrates calibrated depth and extracts mesh/point cloud. Python uniform fusion example and corresponding C++ test source exercise integration. Voxel and mesh configuration are separate. [examples/python/pipelines/rgbd_integration_uniform.py](https://github.com/isl-org/Open3D/blob/2ce4f7e0270a53694e2be651496313256e453c89/examples/python/pipelines/rgbd_integration_uniform.py) · [cpp/open3d/pipelines/integration/ScalableTSDFVolume.cpp](https://github.com/isl-org/Open3D/blob/2ce4f7e0270a53694e2be651496313256e453c89/cpp/open3d/pipelines/integration/ScalableTSDFVolume.cpp) · [README.md](https://github.com/isl-org/Open3D/blob/2ce4f7e0270a53694e2be651496313256e453c89/README.md)

**Inputs, outputs and conventions.** RGB-D with intrinsics and extrinsics to TSDF and geometry. Example inverts stored trajectory pose before integration. Specify depth conversion before fusing and preserve invalid observations.

## U06

**Depth Pro · E02/E04/E05 · Adapter candidate.** depth_pro.py creates encoder/decoder and focal model, then returns depth and focal estimate. cli/run.py is the inference entry point. Boundary metrics source is separate from inference. [src/depth_pro/depth_pro.py](https://github.com/apple-aiml-research/ml-depth-pro/blob/9e65e4dbe9568d23c546fcec53302b10445e109e/src/depth_pro/depth_pro.py) · [src/depth_pro/cli/run.py](https://github.com/apple-aiml-research/ml-depth-pro/blob/9e65e4dbe9568d23c546fcec53302b10445e109e/src/depth_pro/cli/run.py) · [src/depth_pro/eval/boundary_metrics.py](https://github.com/apple-aiml-research/ml-depth-pro/blob/9e65e4dbe9568d23c546fcec53302b10445e109e/src/depth_pro/eval/boundary_metrics.py) · [README.md](https://github.com/apple-aiml-research/ml-depth-pro/blob/9e65e4dbe9568d23c546fcec53302b10445e109e/README.md)

**Inputs, outputs and conventions.** Single RGB and optional focal pixels to metric depth and focal estimate. Maintain original image mapping and distinguish model-estimated metric depth from independent measurements.

## U07

**MoGe / MoGe-2 · E02/E04/E05 · Adapter candidate.** moge/model/v2.py exposes from_pretrained and infer. infer.py creates image/geometry outputs and metrics.py implements separate relative and metric evaluations. Review focused on V2 within a repository also advertising V3. [moge/model/v2.py](https://github.com/microsoft/MoGe/blob/74fbce054ebed49800de42d0ad0e83495065719a/moge/model/v2.py) · [moge/scripts/infer.py](https://github.com/microsoft/MoGe/blob/74fbce054ebed49800de42d0ad0e83495065719a/moge/scripts/infer.py) · [moge/test/metrics.py](https://github.com/microsoft/MoGe/blob/74fbce054ebed49800de42d0ad0e83495065719a/moge/test/metrics.py) · [README.md](https://github.com/microsoft/MoGe/blob/74fbce054ebed49800de42d0ad0e83495065719a/README.md)

**Inputs, outputs and conventions.** RGB to point map, depth, intrinsics and mask with optional metric scale and normals by variant. Check OpenCV axes and output flags per checkpoint. Log crop/resize and valid pixels.

## U08

**MapAnything · E02/E03/E04 · Adapter candidate.** Input validation/postprocessing in mapanything/utils/inference.py, with image-only demo, Colmap exporter and training entry point in scripts. Explicit modalities can be optional. [mapanything/utils/inference.py](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/mapanything/utils/inference.py) · [scripts/demo_images_only_inference.py](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/scripts/demo_images_only_inference.py) · [scripts/train.py](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/scripts/train.py) · [mapanything/utils/colmap_export.py](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/mapanything/utils/colmap_export.py) · [README.md](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/README.md)

**Inputs, outputs and conventions.** RGB, valid optional intrinsics, depth or poses to metric predictions, confidence and geometry. Mask omitted sources and match pose direction to the published input/output conventions. Declare which metric cues were present.

## U09

**StreamVGGT · E02/E03/E05 · Algorithmic adaptation candidate.** Causal aggregator in src/streamvggt/models/aggregator.py carries frame history. Pose utilities decode extrinsics/intrinsics. README describes demo and distributed fine-tuning. [src/streamvggt/models/aggregator.py](https://github.com/wzzheng/StreamVGGT/blob/05682bcb05683c4c71522e9cb618fc8ca349063c/src/streamvggt/models/aggregator.py) · [src/streamvggt/utils/pose_enc.py](https://github.com/wzzheng/StreamVGGT/blob/05682bcb05683c4c71522e9cb618fc8ca349063c/src/streamvggt/utils/pose_enc.py) · [README.md](https://github.com/wzzheng/StreamVGGT/blob/05682bcb05683c4c71522e9cb618fc8ca349063c/README.md)

**Inputs, outputs and conventions.** RGB sequence and cache to predicted geometry/cameras. Pose code documents OpenCV x-right/y-down/z-forward and world-to-camera. Geometry scale requires separate evidence.

## U10

**VolETA++ · E01/E02/E03/E04/E06/E07 · Research reference.** Script pipeline separates segmentation, pose preparation, reconstruction and scaling. src/scaling.py and src/volume_estimation.py handle reference-based volume. Source also includes masking/clustering and external reconstruction scripts. [scripts/run_foodmem.sh](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/scripts/run_foodmem.sh) · [scripts/run_scaling.sh](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/scripts/run_scaling.sh) · [src/kmeanplusplus.py](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/src/kmeanplusplus.py) · [src/scaling.py](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/src/scaling.py) · [src/volume_estimation.py](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/src/volume_estimation.py) · [README.md](https://github.com/GCVCG/VolETAPP/blob/209296560ebdb5b347f3ae866a856f8774e38dbf/README.md)

**Inputs, outputs and conventions.** Recorded views and checkerboard to calibrated mesh/dimensions. Retrospective selection from a captured pool. Document unit and basis in each conversion and match board eligibility.

## U11

**VolE · E02/E03/E04/E05 · Algorithmic adaptation candidate.** VolE_main.sh composes feature/refinement and downstream tools. src/GlobalRegistration.py includes RANSAC and alignment. Transform_Mesh.py and trimesh_volume.py process reconstructed artifacts. [VolE_main.sh](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/VolE_main.sh) · [src/refine_sift.py](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/src/refine_sift.py) · [src/GlobalRegistration.py](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/src/GlobalRegistration.py) · [src/Transform_Mesh.py](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/src/Transform_Mesh.py) · [src/trimesh_volume.py](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/src/trimesh_volume.py) · [README.md](https://github.com/GCVCG/VolE/blob/9ada679503af0dd514188c40a2261f66c1cc890a/README.md)

**Inputs, outputs and conventions.** Mobile capture and device pose evidence to point cloud or mesh and volume. Retain device-pose convention, frame transform, registration residual and reference calibration separately.

## U12

**GenNBV · E03/E05/E06 · Research reference.** gennbv/env implements visual-state agents, occupancy updates and discrete code paths for train/evaluation. The simulator setup is separate from train/train_eval_gennbv.py and wrapped observations. PPO planning is simulator-conditioned. [gennbv/env/config_gennbv_eval.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/env/config_gennbv_eval.py) · [gennbv/env/config_gennbv_train.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/env/config_gennbv_train.py) · [gennbv/env/env_eval_gennbv.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/env/env_eval_gennbv.py) · [gennbv/env/env_train_gennbv.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/env/env_train_gennbv.py) · [gennbv/train/train_eval_gennbv.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/train/train_eval_gennbv.py) · [gennbv/train/train_gennbv.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/train/train_gennbv.py) · [gennbv/wrapper/env_wrapper_gennbv_eval.py](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/gennbv/wrapper/env_wrapper_gennbv_eval.py) · [README.md](https://github.com/zjwzcx/GenNBV/blob/c373f7619f54cff67f7e511ccae3806b22baa3b3/README.md)

**Inputs, outputs and conventions.** Partial visual/history features and simulator-controlled 5-DoF camera actions. Keep world priors, action ranges and collision information separate. Map only to safe observable handheld candidates.

## U13

**BayesianNBV · E03/E05/E06 · Algorithmic adaptation candidate.** exp_runner/base.py organizes iterations and experiment state. scan/camera.py builds camera intrinsics and poses, scan/scan.py simulates measurement, spsr_torch/gp.py computes posterior terms. main_chamfer.py defines task evaluation arms. [bayesian_nbv/exp_runner/base.py](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/bayesian_nbv/exp_runner/base.py) · [bayesian_nbv/scan/camera.py](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/bayesian_nbv/scan/camera.py) · [bayesian_nbv/scan/scan.py](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/bayesian_nbv/scan/scan.py) · [bayesian_nbv/spsr_torch/gp.py](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/bayesian_nbv/spsr_torch/gp.py) · [experiments/main_chamfer.py](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/experiments/main_chamfer.py) · [README.md](https://github.com/jingsenzhu/BayesianNBV/blob/31dd1fe04920b6c51f56d0347e93894bf37bc8fc/README.md)

**Inputs, outputs and conventions.** Observed partial point cloud plus candidate pose and observable task utility to recommendation. Simulation code uses known meshes for experiments. A MenuAR adaptation must sample hypothetical geometry from the current posterior alone.

## U14

**SCONE · E03/E05/E06 · Algorithmic adaptation candidate.** Separate SconeOcc and SconeVis networks. compute_coverage_gain integrates candidate visibility estimates. Pretraining and coverage test entry points are present. [SCONE/SconeOcc.py](https://github.com/Anttwo/SCONE/blob/24f176518a794b69c5aeed81d22c0077ce4b9169/SCONE/SconeOcc.py) · [SCONE/SconeVis.py](https://github.com/Anttwo/SCONE/blob/24f176518a794b69c5aeed81d22c0077ce4b9169/SCONE/SconeVis.py) · [SCONE/pretrain_scone_vis.py](https://github.com/Anttwo/SCONE/blob/24f176518a794b69c5aeed81d22c0077ce4b9169/SCONE/pretrain_scone_vis.py) · [SCONE/test_scone.py](https://github.com/Anttwo/SCONE/blob/24f176518a794b69c5aeed81d22c0077ce4b9169/SCONE/test_scone.py) · [README.md](https://github.com/Anttwo/SCONE/blob/24f176518a794b69c5aeed81d22c0077ce4b9169/README.md)

**Inputs, outputs and conventions.** Partial depth-derived point clouds and candidate locations to estimated visible surface gain. Inspect normalization and view coordinates before applying to bowls or close-up RGB reconstruction.

## U15

**MACARONS · E02/E03/E05/E06 · Research reference.** train.py and demos/macarons_demo.py exercise RGB exploration. Networks separate depth/occupancy and SCONE-derived visibility. test_scenes.py is a research evaluation harness. [demos/macarons_demo.py](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/demos/macarons_demo.py) · [macarons/networks/Macarons.py](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/macarons/networks/Macarons.py) · [macarons/networks/SconeVis.py](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/macarons/networks/SconeVis.py) · [train.py](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/train.py) · [test_scenes.py](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/test_scenes.py) · [README.md](https://github.com/Anttwo/MACARONS/blob/b23c180246bb6291a5a4db6f966693a4dd5c46fd/README.md)

**Inputs, outputs and conventions.** RGB view sequence to depth-derived point clouds, volume occupancy and prospective next view. Validate inferred depth scale and simulated pose directions. No evidence of food-specific gain or scale calibration.

## U16

**FisherRF · E03/E05/E06/E07 · Research reference.** active_train.py manages checkpoint/resume and view/train progression, render.py invokes Gaussian renderer, scene/dataset_readers.py reads COLMAP data. Environment describes the Gaussian stack. [active_train.py](https://github.com/JiangWenPL/FisherRF/blob/b74732812b295189f230a192418375f56cec3bd6/active_train.py) · [scene/dataset_readers.py](https://github.com/JiangWenPL/FisherRF/blob/b74732812b295189f230a192418375f56cec3bd6/scene/dataset_readers.py) · [render.py](https://github.com/JiangWenPL/FisherRF/blob/b74732812b295189f230a192418375f56cec3bd6/render.py) · [README.md](https://github.com/JiangWenPL/FisherRF/blob/b74732812b295189f230a192418375f56cec3bd6/README.md)

**Inputs, outputs and conventions.** Current splats, posed candidate camera metadata and renderer to curvature-informed acquisition evidence. Candidate-pool timing and scale must be explicit. Geometry confidence requires calibration.

## U17

**AL-3DGS · E02/E05/E06/E07 · Unresolved.** Author snapshot contains only README.md and LICENSE. The ICLR paper describes consistency-preserving region partition and robust pose optimization. No implementation files were present. [README.md](https://github.com/csrqli/al-3dgs/blob/98f30ea26d16e676deeac3d63cff76c8d3881cc4/README.md)

**Inputs, outputs and conventions.** Published method proposes view and pose updates from partial splat state with semantic region evidence. Runtime interface, frames and units cannot be checked in code.

## U18

**3D Gaussian Splatting · E03/E05/E07 · Research reference.** train.py fits a Gaussian scene, scene/gaussian_model.py manages Gaussian state and densification, scene/dataset_readers.py loads COLMAP/synthetic cameras. Submodules include native rasterization components. [train.py](https://github.com/graphdeco-inria/gaussian-splatting/blob/54c035f7834b564019656c3e3fcc3646292f727d/train.py) · [scene/gaussian_model.py](https://github.com/graphdeco-inria/gaussian-splatting/blob/54c035f7834b564019656c3e3fcc3646292f727d/scene/gaussian_model.py) · [scene/dataset_readers.py](https://github.com/graphdeco-inria/gaussian-splatting/blob/54c035f7834b564019656c3e3fcc3646292f727d/scene/dataset_readers.py) · [.gitmodules](https://github.com/graphdeco-inria/gaussian-splatting/blob/54c035f7834b564019656c3e3fcc3646292f727d/.gitmodules) · [README.md](https://github.com/graphdeco-inria/gaussian-splatting/blob/54c035f7834b564019656c3e3fcc3646292f727d/README.md)

**Inputs, outputs and conventions.** Multi-view RGB and posed scene data to trained splats, renderings and checkpoints. Reader applies scene normalization. Validate COLMAP/graphics conventions and recover real scale with separate evidence.

## U19

**2D Gaussian Splatting · E03/E05/E07 · Algorithmic adaptation candidate.** render.py calls extraction helpers. GaussianExtractor in utils/mesh_utils.py reconstructs depths and uses Open3D camera conversion/fusion. Scene reader adapts COLMAP inputs. [render.py](https://github.com/hbb1/2d-gaussian-splatting/blob/f3e3b9fa67bbd1c75e05167ff37391d8dab2a678/render.py) · [utils/mesh_utils.py](https://github.com/hbb1/2d-gaussian-splatting/blob/f3e3b9fa67bbd1c75e05167ff37391d8dab2a678/utils/mesh_utils.py) · [scene/dataset_readers.py](https://github.com/hbb1/2d-gaussian-splatting/blob/f3e3b9fa67bbd1c75e05167ff37391d8dab2a678/scene/dataset_readers.py) · [.gitmodules](https://github.com/hbb1/2d-gaussian-splatting/blob/f3e3b9fa67bbd1c75e05167ff37391d8dab2a678/.gitmodules) · [README.md](https://github.com/hbb1/2d-gaussian-splatting/blob/f3e3b9fa67bbd1c75e05167ff37391d8dab2a678/README.md)

**Inputs, outputs and conventions.** Calibrated views to oriented splats and extracted surface. Match camera bases, depth range, bounding scale and mesh rescaling. Check open surfaces and artifacts before volume.

## U20

**SyncDreamer · E03/E05/E07 · Research reference.** generate.py loads a configured diffusion checkpoint and synthesizes multiple views. train_syncdreamer.py and training config provide learned setup. Author README documents downstream neural rendering and Blender conversion. [generate.py](https://github.com/liuyuan-pal/SyncDreamer/blob/cc373c8ed0ef134149c5019e2384d2264649d0a6/generate.py) · [train_syncdreamer.py](https://github.com/liuyuan-pal/SyncDreamer/blob/cc373c8ed0ef134149c5019e2384d2264649d0a6/train_syncdreamer.py) · [configs/syncdreamer.yaml](https://github.com/liuyuan-pal/SyncDreamer/blob/cc373c8ed0ef134149c5019e2384d2264649d0a6/configs/syncdreamer.yaml) · [configs/syncdreamer-train.yaml](https://github.com/liuyuan-pal/SyncDreamer/blob/cc373c8ed0ef134149c5019e2384d2264649d0a6/configs/syncdreamer-train.yaml) · [README.md](https://github.com/liuyuan-pal/SyncDreamer/blob/cc373c8ed0ef134149c5019e2384d2264649d0a6/README.md)

**Inputs, outputs and conventions.** A segmented foreground image and camera elevation conditioning yield synthetic views. Rendering camera setup and shape conventions are model specific. Any reconstructed scale and hidden features remain inferred.

## U21

**Blender · E03/E07/E08 · Adapter candidate.** CMake builds Blender. Cycles BakeManager source covers texture baking. Units headers and CMake testing definitions are present. The glTF exporter is assessed separately under U37. [CMakeLists.txt](https://github.com/blender/blender/blob/a85a252ad97232efa1daa42eba28fce79aeff002/CMakeLists.txt) · [intern/cycles/scene/bake.cpp](https://github.com/blender/blender/blob/a85a252ad97232efa1daa42eba28fce79aeff002/intern/cycles/scene/bake.cpp) · [source/blender/blenkernel/BKE_unit.hh](https://github.com/blender/blender/blob/a85a252ad97232efa1daa42eba28fce79aeff002/source/blender/blenkernel/BKE_unit.hh) · [build_files/cmake/testing.cmake](https://github.com/blender/blender/blob/a85a252ad97232efa1daa42eba28fce79aeff002/build_files/cmake/testing.cmake) · [README.md](https://github.com/blender/blender/blob/a85a252ad97232efa1daa42eba28fce79aeff002/README.md)

**Inputs, outputs and conventions.** Scene objects, cameras, normals and materials to labeled render passes or 3D assets. Store Blender Z-up, scene unit settings, object transforms, lighting and export axes. Fixture dimensions must be explicit.

## U22

**xatlas · E07 · Direct reuse candidate.** C++ public header exposes mesh input, chart computation and packing, and generated atlas exchange. Premake and build workflow files were inspected. [source/xatlas/xatlas.h](https://github.com/jpcy/xatlas/blob/f700c7790aaa030e794b52ba7791a05c085faf0c/source/xatlas/xatlas.h) · [premake5.lua](https://github.com/jpcy/xatlas/blob/f700c7790aaa030e794b52ba7791a05c085faf0c/premake5.lua) · [README.md](https://github.com/jpcy/xatlas/blob/f700c7790aaa030e794b52ba7791a05c085faf0c/README.md)

**Inputs, outputs and conventions.** Mesh vertex/index buffers to UV charts and packed atlas. Use returned source vertex references to preserve seams, normals and evidence indexes. Geometry units are user-supplied.

## U23

**Effective-number class-balanced loss · E01/E05/E06 · Independent reimplementation candidate.** src/cifar_main.py links a long-tail classification training example to the effective-number approach. Repository contains historical TensorFlow/TPU code. [src/cifar_main.py](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/src/cifar_main.py) · [tpu/models/experimental/dcgan/dcgan_main.py](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/tpu/models/experimental/dcgan/dcgan_main.py) · [tpu/models/experimental/deeplab/main.py](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/tpu/models/experimental/deeplab/main.py) · [tpu/models/experimental/distribution_strategy/resnet_estimator.py](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/tpu/models/experimental/distribution_strategy/resnet_estimator.py) · [tpu/models/experimental/distribution_strategy/resnet_keras.py](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/tpu/models/experimental/distribution_strategy/resnet_keras.py) · [README.md](https://github.com/richardaecn/class-balanced-loss/blob/1d7857208a2abc03d84e35a9d5383af8225d4b4d/README.md)

**Inputs, outputs and conventions.** Class counts and labelled training examples to weighted loss with no geometry units. Group-derived class counts must come from the eligible Train split.

## U24

**TorchMetrics · E01/E05 · Direct reuse candidate.** Functional calibration_error.py and segmentation/dice.py implement classification bins and Dice. Tests exercise calibration and GitHub workflow definitions describe CI. [src/torchmetrics/functional/classification/calibration_error.py](https://github.com/Lightning-AI/torchmetrics/blob/276a987b751cafa6ff64953c7dcb1b94d6dc7c94/src/torchmetrics/functional/classification/calibration_error.py) · [src/torchmetrics/functional/segmentation/dice.py](https://github.com/Lightning-AI/torchmetrics/blob/276a987b751cafa6ff64953c7dcb1b94d6dc7c94/src/torchmetrics/functional/segmentation/dice.py) · [README.md](https://github.com/Lightning-AI/torchmetrics/blob/276a987b751cafa6ff64953c7dcb1b94d6dc7c94/README.md)

**Inputs, outputs and conventions.** Logits/probabilities, targets and masks to typed scalar/aggregate scores. Match background, ignore index, bins, macro/micro averaging and per-dish denominators.

## U25

**Avalanche · E05/E06 · Algorithmic adaptation candidate.** ReplayPlugin and storage_policy.py implement experience hooks and bounded exemplar buffers. tests/training/test_replay.py checks balancing and reuse. [avalanche/training/plugins/replay.py](https://github.com/ContinualAI/avalanche/blob/eb075be393e1f458b2c352514ff6c17b5a2c0f4e/avalanche/training/plugins/replay.py) · [avalanche/training/storage_policy.py](https://github.com/ContinualAI/avalanche/blob/eb075be393e1f458b2c352514ff6c17b5a2c0f4e/avalanche/training/storage_policy.py) · [README.md](https://github.com/ContinualAI/avalanche/blob/eb075be393e1f458b2c352514ff6c17b5a2c0f4e/README.md)

**Inputs, outputs and conventions.** Task-labelled experiences to replay batches and checkpoints. Partition by dish/asset group and bind labels, rights and digest before adding any exemplar.

## U26

**model-viewer · E08 · Adapter candidate.** TypeScript features/ar.ts handles browser/native modes and availability. scene-graph.ts supports model/material controls. Monorepo package manifests and unit-test workflow exist. [packages/model-viewer/src/features/ar.ts](https://github.com/google/model-viewer/blob/13c3c9821c9f97b1901ed2956f4e16b9f2477dbc/packages/model-viewer/src/features/ar.ts) · [packages/model-viewer/src/features/scene-graph.ts](https://github.com/google/model-viewer/blob/13c3c9821c9f97b1901ed2956f4e16b9f2477dbc/packages/model-viewer/src/features/scene-graph.ts) · [packages/model-viewer/package.json](https://github.com/google/model-viewer/blob/13c3c9821c9f97b1901ed2956f4e16b9f2477dbc/packages/model-viewer/package.json) · [README.md](https://github.com/google/model-viewer/blob/13c3c9821c9f97b1901ed2956f4e16b9f2477dbc/README.md)

**Inputs, outputs and conventions.** GLB/glTF and optional USDZ to interactive preview or local device AR. Preserve metre units, configured rescale behavior and protected local artifacts. Track unknown device results.

## U27

**Khronos glTF Validator · E07/E08 · Direct reuse candidate.** bin/gltf_validator.dart and node/index.js are CLI/JS boundaries. lib/gltf.dart exposes validation modules. Dart workflow config and package metadata are present. [bin/gltf_validator.dart](https://github.com/KhronosGroup/glTF-Validator/blob/40a561dad1bfaee4f1adbcb3d0fb0718fdf6b200/bin/gltf_validator.dart) · [node/index.js](https://github.com/KhronosGroup/glTF-Validator/blob/40a561dad1bfaee4f1adbcb3d0fb0718fdf6b200/node/index.js) · [lib/gltf.dart](https://github.com/KhronosGroup/glTF-Validator/blob/40a561dad1bfaee4f1adbcb3d0fb0718fdf6b200/lib/gltf.dart) · [pubspec.yaml](https://github.com/KhronosGroup/glTF-Validator/blob/40a561dad1bfaee4f1adbcb3d0fb0718fdf6b200/pubspec.yaml) · [README.md](https://github.com/KhronosGroup/glTF-Validator/blob/40a561dad1bfaee4f1adbcb3d0fb0718fdf6b200/README.md)

**Inputs, outputs and conventions.** glTF/GLB, buffers and optional externally resolved resources to structured messages. Confirm metre convention in specification and restrict resource resolution. Syntax does not establish physical accuracy.

## U28

**MLflow Tracking · E05 · Research reference.** tracking/fluent.py manages active run APIs and metrics, and tracking/file_store.py handles experiment metadata and persisted runs. Python manifest and Windows workflow definition are present. [mlflow/tracking/fluent.py](https://github.com/mlflow/mlflow/blob/0b25e13f1c71e24ee0abeefe2b681f39bb5fb0ce/mlflow/tracking/fluent.py) · [mlflow/store/tracking/file_store.py](https://github.com/mlflow/mlflow/blob/0b25e13f1c71e24ee0abeefe2b681f39bb5fb0ce/mlflow/store/tracking/file_store.py) · [README.md](https://github.com/mlflow/mlflow/blob/0b25e13f1c71e24ee0abeefe2b681f39bb5fb0ce/README.md)

**Inputs, outputs and conventions.** Run parameters, named metrics and artifacts to tracking records. Treat metric units and exact lineage as caller-owned. Prevent cross-purpose or private artifact publication.

## U29

**DUSt3R · E02/E03/E05 · Research reference.** Pairwise AsymmetricCroCo3DStereo, paired inference and global point-cloud optimization are separated in dust3r/model.py, inference.py and cloud_opt/optimizer.py. train.py exists. [dust3r/model.py](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/dust3r/model.py) · [dust3r/inference.py](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/dust3r/inference.py) · [dust3r/cloud_opt/optimizer.py](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/dust3r/cloud_opt/optimizer.py) · [train.py](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/train.py) · [.gitmodules](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/.gitmodules) · [README.md](https://github.com/naver/dust3r/blob/4c24a6ebf04809f2cfe59915e51779c8984aaa40/README.md)

**Inputs, outputs and conventions.** RGB pairs to point maps and confidence in defined image frames. Preset poses in the optimizer are camera-to-world. Recover absolute scale only with eligible cues and keep aligned units explicit.

## U30

**VGGT · E02/E03/E05 · Adapter candidate.** VGGT forward combines shared feature aggregation and camera/depth/point/track heads. pose_enc.py defines pose representation. demo_colmap.py converts predictions to COLMAP and can refine. [vggt/models/vggt.py](https://github.com/facebookresearch/vggt/blob/a288dd0f14786c93483e45524328726ab7b1b4ce/vggt/models/vggt.py) · [vggt/utils/pose_enc.py](https://github.com/facebookresearch/vggt/blob/a288dd0f14786c93483e45524328726ab7b1b4ce/vggt/utils/pose_enc.py) · [demo_colmap.py](https://github.com/facebookresearch/vggt/blob/a288dd0f14786c93483e45524328726ab7b1b4ce/demo_colmap.py) · [README.md](https://github.com/facebookresearch/vggt/blob/a288dd0f14786c93483e45524328726ab7b1b4ce/README.md)

**Inputs, outputs and conventions.** Image tensor sequence to cameras, depth, point maps and optional tracks. OpenCV world-to-camera extrinsics and pixel K. Confirm input normalization and geometry scale externally.

## U31

**SAM 3 · E01/E05 · Fine-tuning candidate.** model_builder.py constructs encoders and predictors. Sam3Processor creates image/prompt state and accepts text and geometric prompts. trainer.py describes distributed training/checkpoints. [sam3/model_builder.py](https://github.com/facebookresearch/sam3/blob/31cb7e624e4fe95301b1be1d4e809111593d2e45/sam3/model_builder.py) · [sam3/model/sam3_image_processor.py](https://github.com/facebookresearch/sam3/blob/31cb7e624e4fe95301b1be1d4e809111593d2e45/sam3/model/sam3_image_processor.py) · [sam3/train/trainer.py](https://github.com/facebookresearch/sam3/blob/31cb7e624e4fe95301b1be1d4e809111593d2e45/sam3/train/trainer.py) · [README.md](https://github.com/facebookresearch/sam3/blob/31cb7e624e4fe95301b1be1d4e809111593d2e45/README.md)

**Inputs, outputs and conventions.** RGB image or sequence and prompts to masks, scores and tracking outputs. Keep image resize mappings, class mapping and prompts. Model confidence needs class/food calibration.

## U32

**MASt3R · E02/E03/E05 · Research reference.** AsymmetricMASt3R extends DUSt3R geometry with local descriptors. fast_nn.py exposes reciprocal matching and blockwise options. train.py exists with inherited model/dependency path. [mast3r/fast_nn.py](https://github.com/naver/mast3r/blob/f5209afc300cec36239a7ac992263f36847bbba0/mast3r/fast_nn.py) · [mast3r/model.py](https://github.com/naver/mast3r/blob/f5209afc300cec36239a7ac992263f36847bbba0/mast3r/model.py) · [train.py](https://github.com/naver/mast3r/blob/f5209afc300cec36239a7ac992263f36847bbba0/train.py) · [.gitmodules](https://github.com/naver/mast3r/blob/f5209afc300cec36239a7ac992263f36847bbba0/.gitmodules) · [README.md](https://github.com/naver/mast3r/blob/f5209afc300cec36239a7ac992263f36847bbba0/README.md)

**Inputs, outputs and conventions.** Image pairs to point maps and descriptors/correspondences. Convert pixel grid/camera basis and verify scale from reference instead of treating metric claims as metrology.

## U33

**TRELLIS.2 · E07 · Not suitable.** Image-to-3D pipeline loads checkpoints and runs sparse structure and geometry stages. Texturing pipeline accepts external meshes. example.py and setup.sh cover export and native installation. [trellis2/pipelines/trellis2_image_to_3d.py](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/trellis2/pipelines/trellis2_image_to_3d.py) · [trellis2/pipelines/trellis2_texturing.py](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/trellis2/pipelines/trellis2_texturing.py) · [setup.sh](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/setup.sh) · [example.py](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/example.py) · [README.md](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/README.md)

**Inputs, outputs and conventions.** Image or image plus mesh to generated geometry/PBR. Asset size/pose are pipeline-relative until independently validated. Hidden geometry and texture remain inferred.

## U34

**Hunyuan3D 2.1 · E07 · Not suitable.** Shape diffusion pipeline lives under hy3dshape and textureGenPipeline under hy3dpaint. Training demo and shape/paint notices were inspected. [hy3dshape/hy3dshape/pipelines.py](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/82920d643c0dc2f7bfd7255f45f62d386edfe60c/hy3dshape/hy3dshape/pipelines.py) · [hy3dpaint/textureGenPipeline.py](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/82920d643c0dc2f7bfd7255f45f62d386edfe60c/hy3dpaint/textureGenPipeline.py) · [hy3dshape/train_demo.sh](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/82920d643c0dc2f7bfd7255f45f62d386edfe60c/hy3dshape/train_demo.sh) · [README.md](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/82920d643c0dc2f7bfd7255f45f62d386edfe60c/README.md)

**Inputs, outputs and conventions.** RGB conditioning to generated shape and PBR textures, optionally packaged as GLB. No measured camera/frame/food-size certification from image inference.

## U35

**VolETA · E01/E02/E03/E04/E07 · Research reference.** workflow.sh and volETA_NeRF.sh compose view preprocessing/pose and neural surface tools. colmap2nerf.py includes variance-of-Laplacian and pose conversion. measurements.py computes mesh measures. [workflow.sh](https://github.com/GCVCG/VolETA-MetaFood/blob/5e9d28346ba3231f15c2792952581d1520db3046/workflow.sh) · [volETA_NeRF.sh](https://github.com/GCVCG/VolETA-MetaFood/blob/5e9d28346ba3231f15c2792952581d1520db3046/volETA_NeRF.sh) · [colmap2nerf.py](https://github.com/GCVCG/VolETA-MetaFood/blob/5e9d28346ba3231f15c2792952581d1520db3046/colmap2nerf.py) · [measurements.py](https://github.com/GCVCG/VolETA-MetaFood/blob/5e9d28346ba3231f15c2792952581d1520db3046/measurements.py) · [README.md](https://github.com/GCVCG/VolETA-MetaFood/blob/5e9d28346ba3231f15c2792952581d1520db3046/README.md)

**Inputs, outputs and conventions.** Recorded smartphone images and scale cues to mesh and estimated size/volume. Distinguish measured multi-view and generative single-view variants. Track camera basis and board scale separately.

## U36

**Nutrition5k utilities · E01/E04/E05 · Research reference.** README defines modalities and dish-level grouping. scripts/compute_eval_statistics.py reads reference/prediction CSVs and summarizes nutrition errors. This is a data/metric utility, not a 3D training framework. [scripts/compute_eval_statistics.py](https://github.com/google-research-datasets/Nutrition5k/blob/c1f80d7227568cd2e3e8dd6ea214f6b08d5cccf1/scripts/compute_eval_statistics.py) · [README.md](https://github.com/google-research-datasets/Nutrition5k/blob/c1f80d7227568cd2e3e8dd6ea214f6b08d5cccf1/README.md)

**Inputs, outputs and conventions.** Dish identifiers, measured ingredient mass and nutrients to evaluation statistics. Recorded multi-angle assets are separate. Nutrition outcomes provide neither exact physical volume nor full independent surface truth.

## U37

**Khronos Blender glTF I/O · E07/E08 · Adapter candidate.** addons/io_scene_gltf2/__init__.py declares add-on operators. Blender export handles gathered objects/material features. io/exp/export.py serializes GLB and tests/export_gltf.py provides an export test path. [Technical.md](https://github.com/KhronosGroup/glTF-Blender-IO/blob/620515ef37b8f420b71b37fd8f4140637eb2b176/Technical.md) · [addons/io_scene_gltf2/__init__.py](https://github.com/KhronosGroup/glTF-Blender-IO/blob/620515ef37b8f420b71b37fd8f4140637eb2b176/addons/io_scene_gltf2/__init__.py) · [addons/io_scene_gltf2/blender/exp/export.py](https://github.com/KhronosGroup/glTF-Blender-IO/blob/620515ef37b8f420b71b37fd8f4140637eb2b176/addons/io_scene_gltf2/blender/exp/export.py) · [addons/io_scene_gltf2/io/exp/export.py](https://github.com/KhronosGroup/glTF-Blender-IO/blob/620515ef37b8f420b71b37fd8f4140637eb2b176/addons/io_scene_gltf2/io/exp/export.py) · [README.md](https://github.com/KhronosGroup/glTF-Blender-IO/blob/620515ef37b8f420b71b37fd8f4140637eb2b176/README.md)

**Inputs, outputs and conventions.** Blender objects, UVs and PBR materials to glTF/GLB. Explicit scene-unit and axis mapping from Blender to glTF. Carry texture color space, extension and artifact metadata.

## U38

**PIQ / BRISQUE · E01/E05 · Adapter candidate.** piq/brisque.py computes luminance statistics and uses an SVM score. Functional and loss interfaces are exposed. tests/test_brisque.py checks grayscale/RGB, reductions and outputs. [piq/brisque.py](https://github.com/photosynthesis-team/piq/blob/9948a52fc09ac5f7fb3618ce64b7086f5c3109da/piq/brisque.py) · [setup.py](https://github.com/photosynthesis-team/piq/blob/9948a52fc09ac5f7fb3618ce64b7086f5c3109da/setup.py) · [README.rst](https://github.com/photosynthesis-team/piq/blob/9948a52fc09ac5f7fb3618ce64b7086f5c3109da/README.rst)

**Inputs, outputs and conventions.** Image tensor with explicit data range and color handling to no-reference image quality estimate. It measures perceptual distortion, not blur-only or expected reconstruction gain.

## U39

**VolTex · E01/E02/E03/E04/E06/E07 · Research reference.** workflow.sh and key_frame_extraction.sh use video extraction, blur and duplicate filtering. blur_fft/blur_detection.py scores samples. measurements.py and Dockerfile_volETA are separate entry/dependency evidence. [workflow.sh](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/workflow.sh) · [key_frame_extraction.sh](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/key_frame_extraction.sh) · [blur_fft/blur_detection.py](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/blur_fft/blur_detection.py) · [measurements.py](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/measurements.py) · [docker/Dockerfile_volETA](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/docker/Dockerfile_volETA) · [README.md](https://github.com/GCVCG/VolTex/blob/81438ec6d5d0c2bd1ef347b226efac5b49fc0ebb/README.md)

**Inputs, outputs and conventions.** Completed RGB clip and prompted food/segmentation evidence to selected images, reconstructions and volume. Pose/scale references need explicit provenance. This selection uses already captured footage.

## U41

**Size Matters · E02/E04/E05 · Unresolved.** The author-linked GitLab commit contains only a generic project README. The paper describes a learned real-scale food reconstruction and portion estimation method. There is no source entry point at the inspected revision. [README.md](https://gitlab.com/viper-purdue/size-matters/-/blob/d98601573894cc561c6f43454f532c5f09bea99c/README.md)

**Inputs, outputs and conventions.** The paper reports RGB to estimated real-scale shape and volume. Code interfaces, model weights, coordinate conventions and calibration could not be verified.
