"""Measure real decoder gradients and checkpoint resume with a synthetic target."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import time

from ai.data_prepare import write_json
from ai.triposr_cpu import CHECKPOINT_HASH, SOURCE_COMMIT, load_upstream
from scripts.check_manifest import sha256


def probe(args):
    import torch

    started = time.monotonic()
    model = load_upstream(args.source, args.weights, args.dino_config, args.threads)
    scene = torch.load(args.latent, map_location='cpu', weights_only=True)
    decoder = model.decoder.train()
    replacement = deepcopy(decoder)
    named = list(decoder.named_parameters())
    if not named:
        raise ValueError('upstream decoder has no trainable parameters')
    def optimizer_for(module):
        module.requires_grad_(True)
        return torch.optim.Adam(module.parameters(), lr=1e-4)

    optimizer = optimizer_for(decoder)
    generator = torch.Generator().manual_seed(47)
    points = torch.rand((256, 3), generator=generator)*1.6-.8
    # Analytic occupancy is only a known target for plumbing, not a food label.
    target = (points.square().sum(dim=1) < .35**2).float()

    def step(module, opt):
        parameters = list(module.parameters())
        reference = [p.detach().clone() for p in parameters]
        opt.zero_grad()
        prediction = model.renderer.query_triplane(module, points, scene[0])['density_act'].reshape(-1)
        loss = torch.nn.functional.mse_loss(prediction.log1p(), target)
        loss.backward()
        gradients = [p.grad for p in parameters if p.grad is not None]
        if not torch.isfinite(loss) or not gradients or any(not torch.isfinite(g).all() for g in gradients):
            raise ValueError('nonfinite loss/gradient or no gradient')
        grad_max = max(g.abs().max().item() for g in gradients)
        opt.step()
        delta = max((p.detach()-old).abs().max().item() for p, old in zip(parameters, reference))
        if not grad_max or not delta:
            raise ValueError('no nonzero gradient or parameter update')
        return {'loss': loss.item(), 'max_gradient': grad_max, 'max_parameter_delta': delta}

    first = step(decoder, optimizer)
    args.output.mkdir(parents=True, exist_ok=False)
    checkpoint = args.output/'decoder.pt'
    torch.save({'step': 1, 'decoder': decoder.state_dict(), 'optimizer': optimizer.state_dict()}, checkpoint)
    saved = torch.load(checkpoint, map_location='cpu', weights_only=True)
    replacement.load_state_dict(saved['decoder'])
    resumed_opt = optimizer_for(replacement)
    resumed_opt.load_state_dict(saved['optimizer'])
    continuous = step(decoder, optimizer)
    resumed = step(replacement, resumed_opt)
    if continuous != resumed or not all(torch.equal(a, b) for a, b in zip(decoder.parameters(), replacement.parameters())):
        raise ValueError('resumed decoder differs from uninterrupted control')
    report = {'scope': 'TripoSR decoder only, frozen input latent, synthetic occupancy supervision',
              'source_commit': SOURCE_COMMIT, 'weights_sha256': CHECKPOINT_HASH,
              'latent_sha256': sha256(args.latent), 'device': 'cpu', 'torch': torch.__version__,
              'seed': 47, 'sample_count': 256, 'optimizer': 'Adam', 'learning_rate': 0.0001,
              'trainable_parameter_count': sum(p.numel() for p in decoder.parameters()),
              'first_step': first, 'resumed_step': resumed, 'resume_matches_control': True,
              'checkpoint_sha256': sha256(checkpoint), 'elapsed_seconds': round(time.monotonic()-started, 2)}
    write_json(args.output/'result.json', report)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('source', 'weights', 'dino-config', 'latent', 'output'):
        parser.add_argument('--'+flag, type=Path, required=True)
    parser.add_argument('--threads', type=int, default=4, choices=range(1, 17), metavar='1..16')
    probe(parser.parse_args())


if __name__ == '__main__':
    main()
