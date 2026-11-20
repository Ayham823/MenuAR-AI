"""Run a pinned upstream TripoSR checkout and export a measured CPU baseline."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
import types

from PIL import Image
from scripts.check_manifest import sha256

SOURCE_COMMIT = '107cefdc244c39106fa830359024f6a2f1c78871'
CHECKPOINT_HASH = '429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee'
CONFIG_HASH = '74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62'
DINO_CONFIG_HASH = 'b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c'


def load_upstream(checkout, checkpoint_dir, dino_config, threads):
    import torch
    import numpy as np
    from skimage.measure import marching_cubes
    from omegaconf import OmegaConf

    if not checkout.joinpath('tsr/system.py').is_file():
        raise ValueError('missing TripoSR checkout')
    commit = subprocess.check_output(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True).strip()
    changes = subprocess.check_output(['git', '-C', str(checkout), 'status', '--porcelain'], text=True)
    if commit != SOURCE_COMMIT or changes.strip():
        raise ValueError('expected a clean, pinned TripoSR checkout')
    weights = checkpoint_dir/'model.ckpt'
    for path, expected in ((weights, CHECKPOINT_HASH), (checkpoint_dir/'config.yaml', CONFIG_HASH),
                           (dino_config, DINO_CONFIG_HASH)):
        if sha256(path) != expected:
            raise ValueError(f'SHA-256 mismatch for {path.name}')
    torch.set_num_threads(threads)
    # The upstream helper reverses the torchmcubes vertex axes. Match that ABI.
    def cpu_marching_cubes(level, threshold):
        vertices, faces, *_ = marching_cubes(level.numpy(), level=threshold)
        return torch.from_numpy(np.ascontiguousarray(vertices[:, ::-1])), torch.from_numpy(faces.copy()).long()

    shim = types.ModuleType('torchmcubes')
    shim.marching_cubes = cpu_marching_cubes
    shim.__spec__ = importlib.util.spec_from_loader('torchmcubes', loader=None)
    sys.modules['torchmcubes'] = shim
    sys.path.insert(0, str(checkout.resolve()))
    from tsr.system import TSR
    from tsr.models.tokenizers import image as tokenizer

    # Upstream uses only DINO's architectural JSON; its parameters are in model.ckpt.
    def local_config(repo_id, filename):
        if repo_id != 'facebook/dino-vitb16' or filename != 'config.json':
            raise ValueError('unexpected external model configuration')
        return str(dino_config.resolve(strict=True))

    tokenizer.hf_hub_download = local_config
    config = OmegaConf.load(checkpoint_dir/'config.yaml')
    OmegaConf.resolve(config)
    model = TSR(config)
    state = torch.load(weights, map_location='cpu', weights_only=True, mmap=True)
    model.load_state_dict(state, strict=True, assign=True)
    model.eval()
    model.renderer.set_chunk_size(8192)
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--dino-config', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resolution', type=int, default=48, choices=range(16, 129), metavar='16..128')
    parser.add_argument('--threads', type=int, default=4, choices=range(1, 17), metavar='1..16')
    parser.add_argument('--save-latent', action='store_true')
    args = parser.parse_args()
    import torch
    os.environ['HF_HUB_OFFLINE'] = '1'
    from ai.data_prepare import write_json
    started = time.monotonic()
    model = load_upstream(args.source, args.weights, args.dino_config, args.threads)
    loaded = time.monotonic()
    with Image.open(args.input) as image:
        image = image.convert('RGBA')
        background = Image.new('RGBA', image.size, (128, 128, 128, 255))
        pixels = Image.alpha_composite(background, image).convert('RGB')
    with torch.inference_mode():
        scene = model(pixels, device='cpu')
        encoded = time.monotonic()
        mesh = model.extract_mesh(scene, has_vertex_color=True, resolution=args.resolution)[0]
    if not len(mesh.vertices) or not len(mesh.faces):
        raise ValueError('inference produced an empty mesh')
    args.output.mkdir(parents=True, exist_ok=False)
    model_path = args.output/'model.glb'
    mesh.export(model_path)
    if args.save_latent:
        torch.save(scene.cpu(), args.output/'scene.pt')
    result = {'schema_version': '0.1', 'status': 'succeeded', 'provider': 'triposr', 'model_path': 'model.glb',
              'error': None, 'device': 'cpu', 'torch': torch.__version__, 'threads': args.threads,
              'source_commit': SOURCE_COMMIT, 'weights_sha256': CHECKPOINT_HASH,
              'config_sha256': sha256(args.weights/'config.yaml'), 'dino_config_sha256': sha256(args.dino_config),
              'input_sha256': sha256(args.input), 'mesh_sha256': sha256(model_path),
              'vertices': len(mesh.vertices), 'faces': len(mesh.faces), 'resolution': args.resolution,
              'model_load_seconds': round(loaded-started, 2), 'encoder_seconds': round(encoded-loaded, 2),
              'elapsed_seconds': round(time.monotonic()-started, 2),
              'peak_rss_mib': round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1)}
    write_json(args.output/'result.json', result)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
