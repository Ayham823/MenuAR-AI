"""Isolated CPU TripoSR worker adapted from MenuAR-AI PR #133.

Run by the approved P02 sandbox. No application credentials or network are mounted.
"""

import argparse
import base64
import importlib.util
import json
import sys
import types
from contextlib import redirect_stdout
from hashlib import file_digest, sha256
from pathlib import Path
from time import monotonic, process_time

CHECKPOINT_HASH = "429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee"
CONFIG_HASH = "74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62"
DINO_CONFIG_HASH = "b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c"


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def load_upstream(checkout, checkpoint_dir, dino_config):
    import numpy as np
    import torch
    from omegaconf import OmegaConf
    from skimage.measure import marching_cubes

    if not checkout.joinpath("tsr/system.py").is_file():
        raise ValueError("missing TripoSR checkout")
    weights = checkpoint_dir / "model.ckpt"
    for path, expected in (
        (weights, CHECKPOINT_HASH),
        (checkpoint_dir / "config.yaml", CONFIG_HASH),
        (dino_config, DINO_CONFIG_HASH),
    ):
        if digest(path) != expected:
            raise ValueError(f"SHA-256 mismatch for {path.name}")
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)

    # The upstream helper reverses the torchmcubes vertex axes. Match that ABI.
    def cpu_marching_cubes(level, threshold):
        vertices, faces, *_ = marching_cubes(level.numpy(), level=threshold)
        return torch.from_numpy(np.ascontiguousarray(vertices[:, ::-1])), torch.from_numpy(
            faces.copy()
        ).long()

    shim = types.ModuleType("torchmcubes")
    shim.marching_cubes = cpu_marching_cubes
    shim.__spec__ = importlib.util.spec_from_loader("torchmcubes", loader=None)
    sys.modules["torchmcubes"] = shim
    sys.path.insert(0, str(checkout.resolve()))
    from tsr.models.tokenizers import image as tokenizer
    from tsr.system import TSR

    # Upstream uses only DINO's architectural JSON; its parameters are in model.ckpt.
    def local_config(repo_id, filename):
        if repo_id != "facebook/dino-vitb16" or filename != "config.json":
            raise ValueError("unexpected external model configuration")
        return str(dino_config.resolve(strict=True))

    tokenizer.hf_hub_download = local_config
    config = OmegaConf.load(checkpoint_dir / "config.yaml")
    OmegaConf.resolve(config)
    model = TSR(config)
    state = torch.load(weights, map_location="cpu", weights_only=True, mmap=True)
    model.load_state_dict(state, strict=True, assign=True)
    model.eval()
    model.renderer.set_chunk_size(8192)
    return model


def main():
    import resource

    from PIL import Image

    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("width", type=int, choices=range(1, 1025), metavar="1..1024")
    args.add_argument("height", type=int, choices=range(1, 1025), metavar="1..1024")
    grid = args.parse_args()
    started, cpu = monotonic(), process_time()
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))
    original = Path("/work/input")
    if not 0 < original.stat().st_size <= 4 * 1024**2:
        raise ValueError("image exceeds comparator bytes")
    Image.MAX_IMAGE_PIXELS = 1024**2
    with Image.open(original, formats=("PNG", "JPEG")) as image:
        if (
            image.size != (grid.width, grid.height)
            or image.mode not in ("RGB", "RGBA")
            or getattr(image, "n_frames", 1) != 1
            or image.getexif().get(274, 1) != 1
        ):
            raise ValueError("expected a single, oriented RGB image on its declared grid")
        rgba = image.convert("RGBA")
        gray = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
        pixels = Image.alpha_composite(gray, rgba).convert("RGB")
    import torch

    if torch.__version__ != "2.15.0+cpu":
        raise ValueError("comparator CPU runtime version mismatch")
    with redirect_stdout(sys.stderr), torch.inference_mode():
        model = load_upstream(
            Path("/bundle/source"),
            Path("/bundle/weights"),
            Path("/bundle/weights/dino-config.json"),
        )
        scene = model(pixels, device="cpu")
        mesh = model.extract_mesh(scene, has_vertex_color=True, resolution=48)[0]
        encoded = mesh.export(file_type="glb")
    if not len(mesh.vertices) or not len(mesh.faces) or not 0 < len(encoded) <= 16 * 1024**2:
        raise ValueError("comparator mesh outside output limits")
    metrics = {
        "input_sha256": digest(original),
        "mesh_sha256": sha256(encoded).hexdigest(),
        "vertices": len(mesh.vertices),
        "triangles": len(mesh.faces),
        "elapsed_s": monotonic() - started,
        "cpu_s": process_time() - cpu,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
    }
    print(
        json.dumps(
            {"metrics": metrics, "mesh_b64": base64.b64encode(encoded).decode("ascii")},
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
