# Phases 12–17 development evidence

| Phase | Completed | Open for the food experiment |
|---|---|---|
| 12 Protocol | Recorded a fixed development config and drafted the real-data comparison rules | Approve licensed assets, budget, supervision, primary metric, failure rules and checkpoint selection |
| 13 Standard training | Trained the genuine TripoSR decoder with uniform draws for three seeds | Fine-tune on approved food data using an object-disjoint setup |
| 14 FAAR | Implemented loss-based sample weights, geometric-stratum balancing, exploration and resumable state | Validate the policy using representative food categories |
| 15 Pilot | Ran three seeds per arm under a matched budget and verified exact resume for all nine runs | Run and independently review a licensed-food pilot before committing to full training |
| 16 Full training | The probe verified the local checkpoint and resume path | Requires approved data, a feasible candidate and compute, and the G3 decision |
| 17 Ablation | Ran a development E3 without equal-stratum balancing and a development E2 preprocessing comparison | Repeat on representative development objects with calibrated reference metrics |

## Measured decoder pilot

Source: [run report](development-decoder-pilot.json). The runs share one frozen upstream example latent and one analytic sphere target. There are 1,536 training points and a separate pool of 1,024 validation points. The two pools have zero identical coordinate triples. Every trained run used 32 Adam steps and 2,048 draws. The nine midpoint replays matched their uninterrupted controls. The overall run completed in 34.3 seconds at 2,029.1 MiB peak RSS on CPU. Runtime includes model loading and checkpoint replay.

Lower MSE is better on this fixture.

| Arm | Mean point MSE | Sample SD across seeds | Mean of equal-stratum MSEs |
|---|---:|---:|---:|
| E0 development, unmodified decoder | 0.49831 | Single reference | 6.88661 |
| E1 development, uniform | 0.04516 | 0.00247 | 0.45253 |
| E1-F development, adaptive and balanced | 0.03052 | 0.00039 | 0.28272 |
| E3 development, adaptive without balancing | 0.03094 | 0.00110 | 0.33455 |

The uniform arm drew 47–62 interior points per seed and the balanced arm drew 576–641. FAAR lowered point MSE by about 32.4% relative to uniform sampling on this particular fixture. The average point-level gap between FAAR and E3 was about 0.00042, and E3 scored better for one seed on that metric. The equal-stratum metric exposes error in rarer strata. These are descriptive results for one synthetic target under three seeds. They do not estimate food reconstruction quality or establish H1 or H2.

## E2 preprocessing smoke

See [the paired run records](e2-preprocessing.json). Compare the original upstream hamburger image from Phase 6 with one pass of the repository's alpha crop, resize and pad pipeline at a 512-pixel target. Keep the TripoSR checkpoint, architecture, marching-cubes resolution and CPU threading fixed. The input and output hashes identify the two variants. Mesh counts and file hashes show whether the geometry changed. No paired calibrated ground truth is available, so this check reports sensitivity to preprocessing without declaring either output better.

To reproduce the variant, create a development image with `ai.data_prepare.normalize_image(source, destination, 512)`, then replace only `--input` in the Phase 6 inference command and write to a new output directory.

## Reproduce and test

Follow the [experiment protocol](../../research/EXPERIMENT_PROTOCOL.md) to rerun the decoder pilot. Full local research tests passed with 39 tests and 21 subtests. Six dedicated sampler tests passed. No weights, input data, latent tensors or checkpoints are committed. MetaFood3D remains gated in [G0-12](https://github.com/Ayham823/MenuAR-AI/issues/13).

The original input produced 1,583 vertices and 3,174 faces. The normalized input produced 1,875 vertices and 3,762 faces. Both completed with distinct output hashes.
