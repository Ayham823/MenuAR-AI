"""Stable identities, display order and checkpoint availability for MenuAR levels."""

from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path


# Keys identify the original pipeline in SQLite, upload URLs and permanent QRs.
LEVELS = (
    ('triposr', 'Basic TripoSR', 'Reconstruct one photo with the pinned TripoSR model on CPU.'),
    ('preprocessing', 'Image Preprocessing', 'Crop transparent borders and fit the image on a 512-pixel canvas before running TripoSR.'),
    ('segmentation', 'Food Segmentation', 'Use a U²-Net foreground mask and optional reviewed plate outline before reconstruction.'),
    ('advanced', 'Advanced Image-to-3D', 'Evaluate stronger pretrained single-image reconstruction models.'),
    ('geometry', 'Geometry Refinement', 'Improve surface shape, edges and mesh defects.'),
    ('pbr', 'PBR Texturing', 'Model surface color, roughness and reflectance.'),
    ('multi-view', 'Multi-View Reconstruction', 'Reconstruct one dish from overlapping photographs.'),
    ('studio', 'Studio Reconstruction', 'Fuse views from a controlled capture session.'),
    ('fine-tuning', 'Food-Specific Fine-Tuning', 'Train a selected reconstruction model using licensed food data.'),
    ('faar', 'FAAR Adaptive Training', 'Compare adaptive sampling with conventional training under matched budgets.'),
    ('view-selection', 'Learned Next-Best-View', 'Optional extension using a learned policy to choose a capture angle.'),
    ('meta-learning', 'Cross-Food Meta-Learning', 'Optional extension to evaluate adaptation to new food categories.'),
    ('photorealistic', 'Photorealistic Food AR', 'Integrate the validated geometry, materials, physical scale and mobile rendering.'),
)
LEVEL_BY_KEY = {key: (number, name) for number, (key, name, _) in enumerate(LEVELS, 1)}
U2NETP_SHA256 = '309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8'


@lru_cache(maxsize=8)
def _pinned(path, modified, size):
    return sha256(path.read_bytes()).hexdigest() == U2NETP_SHA256


def segmentation_configured():
    value = os.environ.get('MENUAR_U2NETP_WEIGHTS')
    if not value:
        return False
    try:
        path = Path(value).resolve(strict=True)
        stat = path.stat()
        return path.is_file() and _pinned(path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return False
