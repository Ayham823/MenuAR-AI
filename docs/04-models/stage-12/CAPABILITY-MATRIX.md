# Provisional candidate capability matrix

These are **static annotations** for all 32 cards. For scientific and food-role relevance see the stated E/T use in each card. Weight compatibility, maintenance dates and reuse grants are pinned in each card and checkpoint table. Latency and working resources for every candidate on MenuAR hardware remain unmeasured. Keep alternatives in their own modality and right-to-use strata when evaluating. [Eligibility and selection criteria](SELECTION-AND-RISKS.md) · [Checkpoint and rights matrix](CHECKPOINTS-AND-RIGHTS.md)

| Candidate | Geometry, appearance or task | Scale basis | Incremental boundary | Training/adaptation evidence | Provisional resource fit | Uncertainty/evidence signal | Integration concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [A01](MODEL-CARDS.md#a01) | Mask; no 3D | — | Single-image | Source train | Small variant lead | Saliency only | Resize/semantic map |
| [A02](MODEL-CARDS.md#a02) | Masks and video tracking | — | Temporal tracking | Distributed source | Gated CUDA path | Prompt confidence | Prompt/labels/AUP |
| [A03](MODEL-CARDS.md#a03) | Feed-forward geometry | Learned or sensor-conditioned metric | Batch | Source train | CPU profile pending; 4.91 GB file | Confidence and valid modalities | Frame/modality adapter |
| [A04](MODEL-CARDS.md#a04) | Points, depth, camera and tracks | Independent physical check required | Batch | Fit recipe | GPU-oriented; CPU unmeasured | Prediction confidence | Pose/unit normalization |
| [A05](MODEL-CARDS.md#a05) | Pairwise point maps | Relative until calibrated | Pairs/align | Source train | Pair graph and memory | Confidence maps | Crop and frame graph |
| [A06](MODEL-CARDS.md#a06) | Local matches and point maps | Metric variant claim, verify | Pairs/align | Source train | CUDA match defaults | Depth and descriptor confidence | Feature/frame normalization |
| [A07](MODEL-CARDS.md#a07) | Cached multi-view geometry | Verify independently | Causal cache | Distributed source | Cache/VRAM and CPU unmeasured | Validity by revision | Reset and pose transforms |
| [A08](MODEL-CARDS.md#a08) | Spatial-memory geometry | Verify independently | Sequential memory | Train source | CUDA recipe, rights/weights open | Scene drift and validity | Sequence/cache/axis |
| [A09](MODEL-CARDS.md#a09) | Point map, depth and optional normals | Learned metric | Single image | Unresolved full reproduction | CPU/settings tentative | Mask and source error | Metric semantics/focal |
| [A10](MODEL-CARDS.md#a10) | Sparse pose and dense option | Known-size input needed | Sparse incremental | No weights | CPU sparse, dense accelerator caveat | Reprojection/residual | Sparse/dense CLI and axes |
| [A11](MODEL-CARDS.md#a11) | Calibrated reference geometry | Reference-calibrated | Implementation dependent | No required learning | CPU sparse and bounded tools | Geometry/reference residual | Multiple-tool normalization |
| [A12](MODEL-CARDS.md#a12) | Generated shape and PBR | Inferred; qualify independently | Separate multi-view offline mode | Source recipes | Native GPU, working set unknown | Evidence status per region | Canonical camera/render conversion |
| [A13](MODEL-CARDS.md#a13) | Generated shape and PBR | Inferred; qualify independently | Single-view or shape-conditioned | Author recipes | 24 GB NVIDIA author minimum | No evidence of physical certainty | Sparse native/asset conversion |
| [A14](MODEL-CARDS.md#a14) | Generated shape and PBR | Inferred; qualify independently | Offline generation | Source demos | 29 GB combined author report | No metrology evidence | Custom terms, PBR metadata |
| [A15](MODEL-CARDS.md#a15) | Per-scene radiance field | Scene-normalized | Offline scene fit | Per-scene | Legacy GPU stack | Render evidence separate | Ray and field/mesh bridge |
| [A16](MODEL-CARDS.md#a16) | Per-scene visual splats | Scene-normalized | Per-scene fit | Per-scene | 24 GB training author target | Appearance vs geometry | CUDA, units and export |
| [A17](MODEL-CARDS.md#a17) | Inferred views/shape | Unverified physical scale | Family dependent, exemplar offline | Released exemplar | Legacy GPU/weights review | Inferred/hallucination labels | Geometry/teacher rights |
| [B01](MODEL-CARDS.md#b01) | Food segmentation | — | Per image | Training/finetune unclear | Multi-backbone resource unknown | Label confidence per dish | SAM/vendored terms |
| [B02](MODEL-CARDS.md#b02) | 2D quality | — | Per image | SVM coefficients separate | CPU feature candidate | Perceptual quality | Intensity range and network |
| [B03](MODEL-CARDS.md#b03) | Depth and focal | Estimated metric | Per image | Limited published code | CPU code path; speed unknown | Mask and focal uncertainty | Depth/units adapter |
| [B04](MODEL-CARDS.md#b04) | Still/video depth | Estimated metric | Prefix restrictions for video | No training source | S small and CPU path; unknown fit | Focal/time validity | Stream causality, custom terms |
| [B05](MODEL-CARDS.md#b05) | Observed depth surface | Input-calibrated | Incremental fusion | No weights | Bounded CPU candidate | Depth/residual diagnostics | Depth scale and voxel budget |
| [B06](MODEL-CARDS.md#b06) | RL camera policy | No direct metrology | Prospective with verified parity | Author simulation | 25 GB VRAM reference | Input/invalid-action audit | Simulator and camera feasibility |
| [B07](MODEL-CARDS.md#b07) | Task-specific NBV | Participant state units | Prospective | Posterior fit | CPU fallback, PyTorch3D unknown | Posterior and task uncertainty | No privileged mesh |
| [B08](MODEL-CARDS.md#b08) | Task-conditioned render ranking | — | Prospective method | Not established | No verified runnable artifact | Renderer uncertainty | Research reimplementation |
| [B09](MODEL-CARDS.md#b09) | Coverage policy | Partial reconstructed units | Prospective | Published train | Legacy Torch/asset constraints | Visibility/model confidence | Separate sensor and rights |
| [B10](MODEL-CARDS.md#b10) | Food scale prior | Estimated metric | Per-image paper method | No accessible source | No executable evidence | Independent validation required | Reference comparator only |
| [B11](MODEL-CARDS.md#b11) | Surfels and mesh | Scale from inputs | Scene fit | Per-scene | CUDA rasterizer | Depth/mesh cross-check | Basis/normalization |
| [B12](MODEL-CARDS.md#b12) | Advisory text/semantics | No measurement | Approved inputs only | Recipe available | 2B route unmeasured | Hallucination/attribution | Optional local adapter |
| [B13](MODEL-CARDS.md#b13) | Mesh/UV/PBR/GLB | Declare units and axis | Export step | No training | CPU tooling candidate | Topology/material checks | Native exporter versions |
| [B14](MODEL-CARDS.md#b14) | Format/device viewing | Physical verification required | View flow | No training | Device/browser dependent | Device and drift evidence | Metres/USDZ validation |
| [B15](MODEL-CARDS.md#b15) | Evaluation & learning primitives | Metric-dependent | Governed replay | Research comparison | CPU utility lead | Calibrated per-task stats | Versions/data custody |

Later review treats frozen/backbone-only, project-owned adaptation and trained scene components as separate configurations. Optimize per-task evidence and the tied integration costs rather than score visually plausible output on nominal metric units. Preserve unknowns, failures and version drift. [Engine matrix](ENGINE-COMPARISON.md) · [Development options](DEVELOPMENT-AND-TRAINING.md)
