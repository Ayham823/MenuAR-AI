# Reconstruction technologies for the product (30 December 2026)

**Question.** Which current tools could improve food models on the project's own computer, and may a
product use them?

**Answer.** Stay with COLMAP cameras and food outlines for now. The next thing to test is
**Depth Anything 3 BASE** for placing the cameras: it is small, runs without a graphics card in
principle, and has an Apache 2.0 licence for code and weights. The large models that invent a whole
object from one photo do not fit this computer, and they show a plausible food, not the one on the
plate.

The computer has an Intel i7-1255U, 16 GB of memory and no NVIDIA card. Every licence below was read
in the official repository or on the official model page on 30 December 2026. "Tested here" means
that this project ran it. Everything else is a proposal. This is no legal advice.

## Cameras from photos

| Tool | Code | Weights | In a product? | Needs | Tested here |
| --- | --- | --- | --- | --- | --- |
| [COLMAP](https://github.com/colmap/colmap) 4.2 (SIFT) | BSD | none | Yes | CPU | Yes, used by three engines |
| COLMAP global mapper | BSD | none | Yes | CPU, 3 s for 24 photos | Yes: links more photos, but turned the cameras of one real burger by 55° (median). Rejected |
| [ALIKED](https://github.com/Shiaoming/ALIKED) + [LightGlue](https://github.com/cvg/LightGlue) | BSD-3, Apache 2.0 | same | Yes. SuperPoint, often used with it, is non-commercial | CPU, 7 times slower than guided SIFT | [Yes, on 18 December](../real_food/LEARNED-MATCHING.md): no gain on the burgers |
| [Depth Anything 3](https://github.com/ByteDance-Seed/Depth-Anything-3) SMALL, BASE | Apache 2.0 | Apache 2.0 | Yes | 137 MB and 542 MB of weights | No. **Proposed next** |
| Depth Anything 3 LARGE, GIANT, NESTED | Apache 2.0 | CC BY-NC 4.0 in the repository. The page of LARGE-1.1 says Apache 2.0, so it counts as non-commercial until the authors clear it up | No | Graphics card | No |
| [MapAnything](https://github.com/facebookresearch/map-anything), `map-anything-apache` | Apache 2.0 | Apache 2.0 (the other checkpoint is CC BY-NC) | Yes | 4.9 GB of weights: too tight for 16 GB of memory | No |
| [VGGT](https://github.com/facebookresearch/vggt) | VGGT licence | `VGGT-1B` CC BY-NC; `VGGT-1B-Commercial` after a request, no military use | Only the commercial checkpoint | 5 GB of weights | No |
| [VGGT-Omega](https://github.com/facebookresearch/vggt-omega) | FAIR non-commercial | same, after a request | No | At least 6 GB of graphics memory | No |

## Shape and colour from many photos

These measure what the photos show.

| Tool | Licence | In a product? | Needs | Tested here |
| --- | --- | --- | --- | --- |
| Outlines (`outline-hull`, `plate-orbit`) | Our own code | Yes | CPU, 1 to 3 minutes | Yes |
| [OpenMVS](https://github.com/cdcseacave/openMVS) | AGPL-3.0 | Only if the product's source is opened, or as a separately offered program after legal advice | CPU | No. Smooth bread lacks the texture that its depth step needs |
| [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting), [2DGS](https://github.com/hbb1/2d-gaussian-splatting) | Inria and MPII, non-commercial | No | NVIDIA card | No |
| [gsplat](https://github.com/nerfstudio-project/gsplat) | Apache 2.0 | Yes | NVIDIA card | No. Splats need a further step to become a GLB or USDZ mesh |

## A whole object from one photo

These generate the unseen sides. Such a model must be marked as generated and cannot count as a
reconstruction.

| Tool | Licence of code and weights | In a product? | Needs |
| --- | --- | --- | --- |
| [TripoSR](https://github.com/VAST-AI-Research/TripoSR) | MIT, MIT | Yes | About 6 GB of graphics memory |
| [InstantMesh](https://github.com/TencentARC/InstantMesh) | Apache 2.0, Apache 2.0. It also loads Zero123++ v1.2, whose page names no licence | Not before that is cleared | NVIDIA card |
| [TRELLIS.2](https://github.com/microsoft/TRELLIS.2) | MIT, MIT. Two of its rendering libraries and DINOv3 have their own terms | After a check of those terms | Linux and 24 GB of graphics memory |
| [SAM 3D Objects](https://github.com/facebookresearch/sam-3d-objects) | SAM licence, after a request | After reading that licence | Linux and 32 GB of graphics memory |
| [Stable Fast 3D](https://huggingface.co/stabilityai/stable-fast-3d) | Stability community licence | Within its conditions | Graphics card |

## Food outlines

| Tool | Licence of code and weights | In a product? | Needs |
| --- | --- | --- | --- |
| Box Cut v3 (ours) | Our own code, no weights | Yes | CPU, 3 s for each photo |
| [SAM 2.1](https://github.com/facebookresearch/sam2) tiny | Apache 2.0, Apache 2.0 | Yes | 39 million parameters, so a CPU is realistic. Needs a point or box, which Box Cut can give |
| [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | MIT, MIT | Yes | 221 million parameters |
| SAM 3 | SAM licence, after a request | After reading that licence | Graphics card |
| [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2) Small | Apache 2.0, Apache 2.0 (Large is CC BY-NC) | Small only | CPU. Gives depth from one photo, not an outline |

## Proposed next experiments

1. **Cameras for smooth food.** Give the 24-photo sets that COLMAP cannot link to Depth Anything 3
   BASE, and compare its cameras with the level L26 linking of all 120 frames. It needs one download
   of 542 MB and the owner's release of the weights.
2. **Outlines.** Compare SAM 2.1 tiny with Box Cut v3 on the uCO3D outlines, for the clips where the
   outlines disagree most.
3. **One rented graphics card** for a fixed list of experiments, if 1 does not link the photos.
