"""Small authored development images with overlap, lighting changes and new regions."""

from random import Random

import torch

from ai.multiview_fixture import F, H, W, _png, project

CENTRES = (
    (0.0, 0.0, 0.0),
    (1.0, 0.0, 0.0),
    (0.5, -0.25, 0.0),
    (0.75, 0.25, 0.0),
    (0.75, -0.5, 0.0),
)


def authored_views():
    rng = Random(63021)
    rasters = [torch.full((H, W), 0.09) for _ in CENTRES]
    centres = tuple(CENTRES)
    for v in range(30, 201, 40):
        for u in range(56, 298, 34):
            z = F / rng.choice((12, 16, 20, 24, 28))
            point = (z * (u - W / 2) / F, -z * (v - H / 2) / F, -z)
            patch = torch.tensor([[rng.uniform(0.20, 0.85) for _ in range(13)] for _ in range(13)])
            for i, (raster, centre) in enumerate(zip(rasters, centres, strict=True)):
                if i < 2 and u >= 235:
                    continue
                x, y = map(round, project(point, centre))
                raster[y - 6 : y + 7, x - 6 : x + 7] = patch
    exposures = ((1, 0), (0.84, 0.07), (0.72, 0.16), (0.65, 0.19), (0.82, 0.11))
    rasters = tuple(
        ((image * scale + bias) * 255).round() / 255
        for image, (scale, bias) in zip(rasters, exposures, strict=True)
    )
    return tuple(_png(raster) for raster in rasters), rasters
