"""Authored, unitless P03 shape. Reference positions never enter the reconstruction."""

from math import cos, radians, sin

import torch
from torch.nn import functional

from ai.multiview_fixture import F, H, W

# Height, vertical radius, horizontal radius, base colour. World coordinates have
# their origin at the first camera. The first two sites are one scene unit apart.
LAYERS = (
    (-1.76, 0.60, 3.06, (216, 130, 53)),
    (-0.93, 0.61, 3.24, (100, 49, 30)),
    (-0.45, 0.19, 3.35, (255, 186, 23)),
    (-0.04, 0.35, 3.07, (220, 51, 28)),
    (0.37, 0.22, 3.51, (121, 176, 53)),
    (0.78, 1.64, 3.12, (222, 137, 55)),
)
ANCHOR = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
PREFIX = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (-0.95, 0.28, 0.0), (0.25, 1.20, 0.0))


def _noise(xyz, volume, scale):
    uv = (xyz / scale).reshape(1, 1, 1, -1, 3)
    return functional.grid_sample(
        volume, uv, align_corners=True, padding_mode="reflection"
    ).flatten()


def render(site, rotation):
    """Trace the nearest visible surface from a calibrated camera-to-world pose."""
    pitch = radians(16)
    basis = torch.tensor(((1, 0, 0), (0, cos(pitch), -sin(pitch)), (0, sin(pitch), cos(pitch))))
    origin = (torch.tensor(site).float() + torch.tensor((0.0, 0.08, 10.8))) @ basis
    v, u = torch.meshgrid(torch.arange(H), torch.arange(W), indexing="ij")
    rays = torch.stack(((u - W / 2) / F, (v - H / 2) / F, torch.ones_like(u)), dim=-1)
    rays = rays @ torch.tensor(rotation).float().T @ basis
    distance = torch.full((H, W), torch.inf)
    rgb = torch.tensor([32.0, 45.0, 49.0]).expand(H, W, 3).clone()
    gen = torch.Generator().manual_seed(64022)
    texture = torch.rand((1, 1, 64, 64, 64), generator=gen)
    for layer, (height, half, radius, colour) in enumerate(LAYERS):
        centre = torch.tensor((0.0, height, 0.0))
        axes = torch.tensor((radius, half, radius))
        a = (rays / axes).square().sum(-1)
        b = ((origin - centre) * rays / axes.square()).sum(-1)
        c = ((origin - centre) / axes).square().sum() - 1
        det = b * b - a * c
        t = (-b - torch.sqrt(det.clamp_min(0))) / a
        visible = (det > 0) & (t > 0) & (t < distance)
        xyz = origin + rays * t.unsqueeze(-1)
        if layer == 5:
            # A cut dome lets the thin filling remain visible at the sides.
            visible &= xyz[:, :, 1] >= height
        if layer == 4:
            edge = torch.atan2(xyz[:, :, 2], xyz[:, :, 0])
            visible &= xyz[:, :, [0, 2]].norm(dim=2) < radius - 0.14 + 0.12 * torch.sin(17 * edge)
        distance[visible] = t[visible]
        surface = xyz[visible]
        normal = functional.normalize((surface - centre) / axes.square(), dim=1)
        light = 0.75 + 0.28 * (normal @ torch.tensor([-0.55, 0.72, 0.42]))
        grain = _noise(surface, texture, 3.8)
        fine = _noise(surface, texture, 1.76)
        shade = light + 0.56 * (grain - 0.5) + 0.36 * (fine - 0.5)
        paint = torch.tensor(colour).float() * shade[:, None]
        if layer == 5:
            seed = _noise(surface * torch.tensor([0.72, 1.45, 1.55]), texture, 5.8)
            paint[seed > 0.782] = torch.tensor([255.0, 236.0, 174.0])
        if layer == 1:
            paint[grain > 0.77] = torch.tensor([212.0, 136.0, 76.0])
        rgb[visible] = paint
    rgb = rgb.round().clamp(0, 255).to(torch.uint8)
    gray = (rgb.float() @ torch.tensor((0.299, 0.587, 0.114))).round() / 255
    return gray, rgb, distance
