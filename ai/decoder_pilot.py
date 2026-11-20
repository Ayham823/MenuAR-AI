"""Compare matched decoder training policies on a synthetic development fixture."""

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import platform
import resource
from statistics import mean, stdev
import time

import torch

from ai.data_prepare import read_json, write_json
from ai.faar_sampling import AdaptiveSampler
from ai.triposr_cpu import CHECKPOINT_HASH, CONFIG_HASH, DINO_CONFIG_HASH, SOURCE_COMMIT, load_upstream
from scripts.check_manifest import sha256


ARMS = {'E1-development': 'uniform', 'E1-F-development': 'faar', 'E3-development': 'faar_no_balance'}


def validate_config(config):
    if config['schema_version'] != '0.1' or config['purpose'] != 'development':
        raise ValueError('only development config v0.1 is supported')
    for key, lower, upper in (('train_points', 256, 16384), ('validation_points', 256, 16384),
                              ('steps', 2, 256), ('batch_size', 1, 512), ('data_seed', 0, 2**31-2)):
        value = config[key]
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError(f'{key} must be an integer in [{lower}, {upper}]')
    seeds = config['seeds']
    if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 8
            or any(type(seed) is not int or not 0 <= seed < 2**31 for seed in seeds)
            or len(set(seeds)) != len(seeds)):
        raise ValueError('provide one to eight distinct nonnegative 31-bit seeds')
    rate = config['learning_rate']
    if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 < rate < 1:
        raise ValueError('learning rate must be finite and between zero and one')


def analytic_points(count, seed):
    generator = torch.Generator().manual_seed(seed)
    points = torch.rand((count, 3), generator=generator)*1.6-0.8
    radius = points.square().sum(dim=1).sqrt()
    target = (radius < 0.35).float()
    strata = ['interior' if value < 0.30 else 'surface_band' if value < 0.40 else 'exterior'
              for value in radius.tolist()]
    if len(set(strata)) != 3:
        raise ValueError('development fixture must contain all three geometric strata')
    return points, target, strata


def losses(renderer, decoder, scene, points, target):
    density = renderer.query_triplane(decoder, points, scene)['density_act'].reshape(-1)
    values = (density.log1p()-target).square()
    if not torch.isfinite(values).all():
        raise ValueError('nonfinite squared loss')
    return values


def score(renderer, decoder, scene, data):
    points, target, strata = data
    decoder.eval()
    with torch.no_grad():
        values = losses(renderer, decoder, scene, points, target)
    grouped = {label: mean(value for value, stratum in zip(values.tolist(), strata) if stratum == label)
               for label in sorted(set(strata))}
    return {'point_mean': values.mean().item(), 'equal_stratum_mean': mean(grouped.values()), 'by_stratum': grouped}


def train_range(renderer, decoder, scene, training, sampler, optimizer, batch_size, start, end):
    points, target, strata = training
    decoder.train()
    trace = []
    draws = Counter()
    for step in range(start, end):
        indices = sampler.draw(batch_size)
        optimizer.zero_grad(set_to_none=True)
        values = losses(renderer, decoder, scene, points[indices], target[indices])
        average = values.mean()
        average.backward()
        gradients = [parameter.grad for parameter in decoder.parameters() if parameter.grad is not None]
        if not gradients or any(not torch.isfinite(gradient).all() for gradient in gradients):
            raise ValueError(f'missing or nonfinite gradients at step {step+1}')
        optimizer.step()
        if any(not torch.isfinite(parameter).all() for parameter in decoder.parameters()):
            raise ValueError(f'nonfinite decoder parameters at step {step+1}')
        sampler.observe(indices, values.detach().tolist())
        draws.update(strata[index] for index in indices)
        trace.append({'indices': indices, 'loss': average.item()})
    return trace, draws


def train_arm(model, scene, training, validation, config, arm, seed, output, input_digests):
    mode = ARMS[arm]
    steps, batch_size = config['steps'], config['batch_size']
    checkpoint_step = steps//2
    settings = {key: config[key] for key in ('momentum', 'exploration', 'difficulty_floor')}

    def new_state():
        decoder = deepcopy(model.decoder).requires_grad_(True)
        optimizer = torch.optim.Adam(decoder.parameters(), lr=config['learning_rate'])
        return decoder, optimizer, AdaptiveSampler(training[2], seed, mode=mode, **settings)

    def segment(state, start, end):
        decoder, optimizer, sampler = state
        return train_range(model.renderer, decoder, scene, training, sampler, optimizer, batch_size, start, end)

    state = new_state()
    decoder, optimizer, sampler = state
    timing = time.monotonic()
    _, first_draws = segment(state, 0, checkpoint_step)
    checkpoint = output/f'{arm}-{seed}.pt'
    torch.save({'step': checkpoint_step, 'seed': seed, 'arm': arm, 'inputs': input_digests,
                'decoder': decoder.state_dict(), 'optimizer': optimizer.state_dict(),
                'sampler': sampler.state_dict()}, checkpoint)
    expected, last_draws = segment(state, checkpoint_step, steps)
    compute_seconds = time.monotonic()-timing

    restored = torch.load(checkpoint, map_location='cpu', weights_only=True)
    if (restored['step'], restored['arm'], restored['seed'], restored['inputs']) != (checkpoint_step, arm, seed, input_digests):
        raise ValueError('checkpoint does not match the run specification')
    resumed = new_state()
    resumed_decoder, resumed_optimizer, resumed_sampler = resumed
    resumed_decoder.load_state_dict(restored['decoder'])
    resumed_optimizer.load_state_dict(restored['optimizer'])
    resumed_sampler.load_state_dict(restored['sampler'])
    replay, _ = segment(resumed, restored['step'], steps)
    if (replay != expected or sampler.state_dict() != resumed_sampler.state_dict()
            or not all(torch.equal(before, after) for before, after in zip(decoder.parameters(), resumed_decoder.parameters()))):
        raise ValueError(f'resume differs from the uninterrupted control for {arm}, seed {seed}')
    return {'arm': arm, 'seed': seed, 'sampling': mode, 'optimizer_steps': steps, 'training_draws': steps*batch_size,
            'draws_by_stratum': dict(first_draws+last_draws), 'final_stratum_mass': sampler.category_mass(),
            'validation': score(model.renderer, decoder, scene, validation), 'checkpoint_step': checkpoint_step,
            'checkpoint_sha256': sha256(checkpoint), 'resume_matches_control': True,
            'train_and_checkpoint_seconds': round(compute_seconds, 3)}


def summarize(runs):
    summary = {}
    for arm in ARMS:
        values = [run['validation']['point_mean'] for run in runs if run['arm'] == arm]
        summary[arm] = {'mean_point_mse': mean(values), 'sample_sd': stdev(values) if len(values) > 1 else None}
    return summary


def run(args):
    config = read_json(args.config)
    validate_config(config)
    if args.output.exists():
        raise FileExistsError('select a new output directory')
    started = time.monotonic()
    model = load_upstream(args.source, args.weights, args.dino_config, args.threads)
    scene = torch.load(args.latent, map_location='cpu', weights_only=True).detach()[0]
    train = analytic_points(config['train_points'], config['data_seed'])
    validation = analytic_points(config['validation_points'], config['data_seed']+1)
    digests = {'upstream_weights': CHECKPOINT_HASH, 'upstream_config': CONFIG_HASH, 'dino_config': DINO_CONFIG_HASH,
               'latent': sha256(args.latent), 'pilot_config': sha256(args.config)}
    args.output.mkdir(parents=True, exist_ok=False)
    baseline = score(model.renderer, model.decoder, scene, validation)
    runs = [train_arm(model, scene, train, validation, config, arm, seed, args.output, digests)
            for seed in config['seeds'] for arm in ARMS]
    report = {'purpose': 'development', 'supervision': 'analytic sphere on a shared frozen upstream example latent',
              'target_unit': 'synthetic 3D query point', 'validation_unit': 'disjoint point draw, same latent and sphere',
              'source_commit': SOURCE_COMMIT, 'input_sha256': digests, 'config': config,
              'device': 'cpu', 'torch': str(torch.__version__), 'python': platform.python_version(), 'threads': args.threads,
              'trainable_parameters': sum(parameter.numel() for parameter in model.decoder.parameters()),
              'train_stratum_counts': dict(Counter(train[2])), 'validation_stratum_counts': dict(Counter(validation[2])),
              'E0-development': baseline, 'arms': runs, 'summary': summarize(runs),
              'elapsed_seconds': round(time.monotonic()-started, 2),
              'peak_rss_mib': round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1)}
    write_json(args.output/'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('source', 'weights', 'dino-config', 'latent', 'output'):
        parser.add_argument('--'+flag, type=Path, required=True)
    parser.add_argument('--config', type=Path, default=Path(__file__).parent/'configs/decoder_development_v1.json')
    parser.add_argument('--threads', type=int, default=4, choices=range(1, 17), metavar='1..16')
    report = run(parser.parse_args())
    print(json.dumps(report['summary'], indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
