# MenuAR AI experiment protocol

Status **development protocol fixed for the recorded CPU run**. The food-data protocol remains a draft until the team reviews the licensed dataset, renderer and training budget. Follow [the milestone plan](../project/WORK_PLAN_AR.md) for the underlying stage criteria.

## Research comparisons

| Arm | Definition for the food experiment | Comparison |
|---|---|---|
| E0 | Frozen original model | Reference for E1 |
| E1 | Standard food fine-tuning with uniform sample draws | H2 against E0 |
| E1-F | Same adaptation and training settings as E1, using FAAR | H1 against E1 |
| E2 | One preregistered preprocessing change in the chosen arm | Preprocessing ablation |
| E3 | E1-F with equal-category allocation disabled | Contribution of category balancing |

## Before a food run

1. Record approved data access and licenses, actual release, provenance, asset agreement and camera metadata. Set the object identity before grouping its crops, views and derivatives. Audit the final manifests and reserve an object-disjoint locked test. Preserve content and split hashes.
2. Fix the exact model, upstream checkpoint, trainable modules, target supervision, renderer, camera pairs, masks and background treatment. Confirm valid matching views. Keep the as-delivered reconstruction and metric calculations reproducible.
3. Fix training budget, seeds, steps, batch size, optimizer settings, evaluation cadence and checkpoint selection policy. Match trainable parameters and starting weights between E1 and E1-F. Record CPU/GPU timing and memory separately from sample/step counts. Use identical splits for comparisons and account for generation failures in denominators.
4. Choose metrics and direction before the locked test. LPIPS is a candidate if the paired real renders are credible. SSIM and silhouette IoU are companions, with geometry metrics restricted to aligned and scaled references. Report paired differences per object and uncertainty across objects and seeds. For development diagnostics record losses separately from reconstruction quality.
5. Select configurations on development and validation. Lock the analysis code, configs, model checkpoints and test manifest before opening the independent test. Report negative outcomes and failures. Peer review the evidence before declaring a gate accepted.

Pending decisions are the released food sample and rights, target or reconstruction supervision, representative compute budget, checkpoint selection rule, alignment validity, final metric and failure handling. Purdue access for MetaFood3D is tracked in [G0-12](https://github.com/Ayham823/MenuAR-AI/issues/13). The local prototype uses a different, synthetic development fixture.

## Development pilot v1

The versioned config is [`ai/configs/decoder_development_v1.json`](../../ai/configs/decoder_development_v1.json). All runs use the pinned original TripoSR decoder, a shared frozen latent from the upstream hamburger example and a synthetic binary sphere target over 3D points. Generate the training and validation points separately from fixed seeds. Interior, surface band and exterior are **geometric strata**, not food categories. Shared latent and target shape make this a held-out-point diagnostic, not object-disjoint research validation.

Freeze the decoder initialization, Adam learning rate, the data pools, 32 optimizer steps, 64 draws per step, and seeds 47, 53 and 59 across arms. The objective is squared error between `log1p(density)` and the target. Report the fixed validation pool's point mean, equal-stratum mean and stratum-level losses, plus each arm's mean and sample standard deviation across the three seeds. The development E0 is the unmodified decoder scored on those same points.

For sample `i`, FAAR initializes difficulty `d_i = 1`, updates it after an observed training batch via `d_i ← momentum × d_i + (1 − momentum) × average_loss_i`, and floors its sampling score at the configured positive value. `E1-F-development` gives each stratum equal adaptive mass, then distributes its mass by score within that stratum. `E3-development` normalizes scores over all training samples. Both mix their adaptive probabilities with configured uniform exploration. `E1-development` draws uniformly. Every arm uses replacement and validation losses never feed the sampler.

Save decoder, Adam state and sampler state at the midpoint. Replay the remaining steps and check exact draws, losses and parameter equality within the same CPU run. The replay checks recoverability and is outside the matched training budget. Abort on nonfinite loss, gradients or parameters, or a replay mismatch. Record counts, provenance, runtime and peak RSS in `report.json`. Keep local binary checkpoints in scratch storage.

## Reproduce the CPU run

Use the research checkout and the Phase 6 local source, configs, weights and latent. Follow the [Phase 6 guide](PHASES_0_11.md#reproduce-the-cpu-model-checks) if they are missing. Use a new output directory.

```bash
export MENUAR_PHASE6=/home/win11/MenuAR-AI/.local/phase11
python -m ai.decoder_pilot \
  --source "$MENUAR_PHASE6/TripoSR" \
  --weights "$MENUAR_PHASE6/weights" \
  --dino-config "$MENUAR_PHASE6/weights/dino-config.json" \
  --latent "$MENUAR_PHASE6/hamburger-run/scene.pt" \
  --config ai/configs/decoder_development_v1.json \
  --output "$(mktemp -d)/decoder-pilot"
```

See the [recorded development results](../evidence/phase15/README.md) for the measured outcome and remaining conditions. This run does not determine the final model or establish an effect on food reconstruction.
