# MenuAR AI phases 0 to 11

This branch adds CPU research tools and records the current acceptance evidence.
The foundation pull request and original GitHub task IDs remain the review path.

| Phase | Evidence and remaining acceptance |
|---|---|
| 0 Project foundation | Repository skeleton, contribution guide and two-person workflow are in PR #127. Independent review remains open. |
| 1 Environment | Ubuntu WSL, Python 3.12, PyTorch CPU, separate backend environment and tested research dependencies. No CUDA device demonstrated. |
| 2 GitHub and CI | 125 tasks, seven milestones, branch workflow, source companions and CI. Protection, personal assignments and team review remain open. |
| 3 Research framing | H1 and H2, baselines, scope and decision records are documented. Supervisor acceptance and experimental freeze remain open. |
| 4 Resources and licenses | Public sources and known restrictions audited below. Actual research data and any shared compute still require a decision. |
| 5 Candidate models | Upstream inputs, weights and training deliveries compared below. TripoSR is a baseline candidate. |
| 6 Real inference | The pinned TripoSR checkpoint generated a vertex-colored GLB on CPU from the upstream hamburger image. See the measured run below. |
| 7 Training feasibility | A real decoder update and exact optimizer resume passed on a frozen inference latent and a synthetic target. Food supervision and end-to-end adaptation remain open. |
| 8 Dataset | Versioned input manifest and a local preparation CLI exist. MetaFood3D requires approval/password. Fixtures validate the plumbing. |
| 9 Preprocessing | EXIF, optional supplied mask, crop, aspect-preserving resize, transparent padding and source hash. Learned segmentation remains open. |
| 10 Split audit | Reproducible whole-object splits, exact-content checks and preservation of explicitly assigned holdouts. Real dataset splits and near-duplicate audit remain open. |
| 11 Evaluation | Development-only orthographic silhouette, IoU, SSIM, optional LPIPS v0.1 and per-object aggregation. Real calibrated pairs, final metric selection and optional aligned 3D metrics remain open. |

## Candidate and license review

| Candidate | Upstream evidence | Decision |
|---|---|---|
| [TripoSR source](https://github.com/VAST-AI-Research/TripoSR) and [weights](https://huggingface.co/stabilityai/TripoSR/tree/9700b06c1641864ecbbe5eb0d89b967f3045cd5e) | MIT source and published checkpoint metadata. Single RGB input to triplane and vertex-colored mesh. Public inference code and example inputs. | First CPU inference and limited decoder probe. Keep upstream assets and outputs local. |
| [Pixal3D](https://github.com/TencentARC/Pixal3D) | TRELLIS-based main branch with CUDA-oriented dependencies. Staged training expects aligned rendered conditioning and stage-specific latents. | Revisit with a compatible GPU, exact branch and cleared weights/backbone terms. |
| [InstantMesh](https://github.com/TencentARC/InstantMesh) | Apache-2.0 source. Upstream provides inference and reconstruction training code, with an eight-GPU example and no supplied training dataset. | GPU candidate after verifying weights/dependency terms and a compatible data loader. |

[Purdue's MetaFood3D page](https://lorenz.ecn.purdue.edu/~food3d/) describes an
access request followed by approval and a download password. It states noncommercial
research and CC BY-NC 4.0. Record attribution and changes with assets. The site lists
637 objects across 108 types, while the [paper revision](https://arxiv.org/abs/2409.01966v2)
reports 743 across 131. Verify the files/version actually provisioned. No access form
has been submitted or assets downloaded. Keep research assets out of Git and out of
the storefront. After approved access, inspect a small real sample with matching
mesh, rendered views and camera metadata before accepting the release.

The machine exposes roughly 7.6 GiB of RAM to WSL and uses CPU PyTorch. Model
weights take about 1.68 GB of local disk. Storage and runtime are measured separately
from GPU cost. No cloud resources were started.

## Try the data and evaluation tools

Run from this branch's checkout in Ubuntu. Substitute an unused output path.

```bash
python -m pip install -r ai/requirements-tools.txt
python -m ai.data_prepare data/examples/manifest_v0_1/manifest.json /tmp/menuar-prepared --size 256
python scripts/check_manifest.py /tmp/menuar-prepared/manifest.json
python -m ai.evaluate_views score data/examples/evaluation_v0_1/views.json
python -m unittest discover -s tests/unit -p test_phase11_research.py -v
```

The preparation demo produces two validated development images. The evaluation
example uses identical development masks and RGB images and returns 1.0 for both
metrics. A regression test moves an aligned mesh while holding the camera fixed
and expects lower IoU. View aggregation weights objects equally. SSIM operates on
paired supplied RGB, not shaded renders from the silhouette renderer. See the
[SSIM API](https://scikit-image.org/docs/stable/api/skimage.metrics.html#skimage.metrics.structural_similarity).

## Reproduce the CPU model checks

Use Python 3.12 with an installed CPU PyTorch build. Install the pinned auxiliary
dependencies. Set a scratch directory outside the checkout and use it for exports.
Download the exact upstream files. Checkpoint download is approximately 1.68 GB.

```bash
python -m pip install -r ai/requirements-triposr.txt
export MENUAR_RESEARCH_DIR=/tmp/menuar-phase11
mkdir -p "$MENUAR_RESEARCH_DIR/weights"
git clone https://github.com/VAST-AI-Research/TripoSR.git "$MENUAR_RESEARCH_DIR/TripoSR"
git -C "$MENUAR_RESEARCH_DIR/TripoSR" checkout --detach 107cefdc244c39106fa830359024f6a2f1c78871
TRIPOSR_RELEASE=https://huggingface.co/stabilityai/TripoSR/resolve/9700b06c1641864ecbbe5eb0d89b967f3045cd5e
curl -fL "$TRIPOSR_RELEASE/config.yaml" -o "$MENUAR_RESEARCH_DIR/weights/config.yaml"
curl -fL "$TRIPOSR_RELEASE/model.ckpt" -o "$MENUAR_RESEARCH_DIR/weights/model.ckpt"
curl -fL https://huggingface.co/facebook/dino-vitb16/resolve/main/config.json -o "$MENUAR_RESEARCH_DIR/weights/dino-config.json"
python -m ai.triposr_cpu --source "$MENUAR_RESEARCH_DIR/TripoSR" --weights "$MENUAR_RESEARCH_DIR/weights" \
  --dino-config "$MENUAR_RESEARCH_DIR/weights/dino-config.json" \
  --input "$MENUAR_RESEARCH_DIR/TripoSR/examples/hamburger.png" --output "$MENUAR_RESEARCH_DIR/run" --save-latent
python -m ai.probe_triposr_decoder --source "$MENUAR_RESEARCH_DIR/TripoSR" --weights "$MENUAR_RESEARCH_DIR/weights" \
  --dino-config "$MENUAR_RESEARCH_DIR/weights/dino-config.json" \
  --latent "$MENUAR_RESEARCH_DIR/run/scene.pt" --output "$MENUAR_RESEARCH_DIR/probe"
```

The decoder probe is a technical acceptance check, using a frozen scene latent
and synthetic sphere supervision. It cannot establish a valid food training task,
checkpoint quality or FAAR improvement. Locked Test remains outside this branch.

## Measured model results

The first startup failed because the upstream utility module imports rembg.
Installing the pinned `rembg[cpu]` runtime resolved it. A CPU run with Torch
2.15.0+cpu, four threads and marching-cubes resolution 48 produced 1,583 vertices
and 3,174 faces. Timed model loading, inference and mesh export took 122 seconds
with 1,823.2 MiB peak RSS. End-to-end process time with Python startup and imports
was 156.22 seconds. See [inference evidence](../evidence/phase11/triposr-inference.json).

The separate decoder probe trained 41,284 real parameters. Max absolute gradient
was about 3.914 and max absolute parameter update was about 0.00010002 in the
first Adam step. A fresh decoder and optimizer restored from the checkpoint gave
the identical next update to an uninterrupted control. The complete probe took
38.69 seconds. [Decoder evidence](../evidence/phase11/triposr-decoder.json).

## Optional perceptual distance

In a separate Python 3.12 environment, install CPU PyTorch and torchvision before
LPIPS. The first run may fetch the upstream SqueezeNet trunk. The report records
its SHA-256 and the calibration weights' SHA-256. A development smoke metric does
not choose the backbone or protocol for final evaluation. Use matched RGB renders
of at least 64 by 64 pixels. [Official LPIPS implementation](https://github.com/richzhang/PerceptualSimilarity).

The identical development pair measured IoU 1.0, SSIM 1.0 and LPIPS 0.0.
[Evaluation evidence](../evidence/phase11/development-evaluation.json).

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.15.0+cpu' 'torchvision==0.29.2+cpu'
python -m pip install lpips==0.1.4 -r ai/requirements-tools.txt
python -m ai.evaluate_views score data/examples/evaluation_v0_1/views.json --lpips
```
