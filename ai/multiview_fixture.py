"""Generate and reconstruct authored calibrated rasters, with independent analytic checks."""

import argparse
import json
from dataclasses import asdict
from hashlib import sha256
from math import dist
from pathlib import Path
from random import Random
from struct import pack
from time import perf_counter, process_time
from zlib import compress, crc32

import torch

from ai.contracts.capture import ImageGrid
from ai.contracts.core import ArtifactRef
from ai.contracts.spatial import PinholeIntrinsics
from ai.multiview import CalibratedImage, match_features, reconstruct_pair, refine_cloud
from training.resources import peak_rss_bytes

W, H, F = 320, 240, 260
CENTRES = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, -0.25, 0.0))


def _png(raster):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    rows = ((raster * 255).round().to(torch.uint8)).tolist()
    raw = b"".join(b"\0" + bytes(row) for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", compress(raw))
        + chunk(b"IEND", b"")
    )


def project(point, centre):
    """Independent authored camera coordinates are x-right, y-up, and z-back."""
    x, y, z = (a - b for a, b in zip(point, centre, strict=True))
    return W / 2 + F * x / -z, H / 2 - F * y / -z


def fixture():
    rng = Random(4804)
    rasters = tuple(torch.full((H, W), 0.06) for _ in CENTRES)
    depths = []
    for v in range(34, 214, 38):
        for u in range(58, 300, 38):
            z = F / rng.choice((12, 16, 20, 24, 28))
            point = (z * (u - W / 2) / F, -z * (v - H / 2) / F, -z)
            patch = torch.tensor([[rng.uniform(0.15, 0.94) for _ in range(11)] for _ in range(11)])
            for raster, centre in zip(rasters, CENTRES, strict=True):
                x, y = map(round, project(point, centre))
                raster[y - 5 : y + 6, x - 5 : x + 6] = patch
            depths.append((u, v, z))
    calib = json.dumps(
        {"width": W, "height": H, "fx": F, "fy": F, "cx": W / 2, "cy": H / 2},
        sort_keys=True,
    ).encode()
    intrinsics = PinholeIntrinsics(
        ImageGrid(W, H),
        F,
        F,
        W / 2,
        H / 2,
        ArtifactRef("calibration.json", sha256(calib).hexdigest()),
    )
    rasters = tuple((image * 255).round() / 255 for image in rasters)
    media = tuple(_png(image) for image in rasters)
    images = tuple(
        CalibratedImage(
            f"view-{i}", ArtifactRef(f"view-{i}.png", sha256(body).hexdigest()), intrinsics
        )
        for i, body in enumerate(media, start=1)
    )
    return images, rasters, media, calib, depths


def execute():
    images, rasters, media, calib, depths = fixture()
    pair_matches = match_features(rasters[0], rasters[1])
    initial = reconstruct_pair(*images[:2], pair_matches, session_id="p03-authored")
    third_matches = dict(match_features(rasters[0], rasters[2]))
    observed = tuple(
        (i, third_matches[t.pixels[0]])
        for i, t in enumerate(initial.tracks)
        if t.pixels[0] in third_matches
    )
    revised = refine_cloud(initial, images[2], observed)
    errors = []
    for track in revised.tracks:
        u, v = track.pixels[0]
        nearby = [z for x, y, z in depths if max(abs(u - x), abs(v - y)) <= 8]
        if len(nearby) != 1:
            raise ValueError("reconstructed feature has no independent authored patch reference")
        (z,) = nearby
        ref = (z * (u - W / 2) / F, -z * (v - H / 2) / F, -z)
        errors.append(dist(track.point.position, ref))
    result = {
        "classification": "authored_synthetic_geometry",
        "coordinate_unit": "scene_unit",
        "pair_matches": len(pair_matches),
        "initial_tracks": len(initial.tracks),
        "additional_observations": len(observed),
        "three_view_verified": sum(len(t.pixels) == 3 for t in revised.tracks),
        "max_independent_point_error_scene_units": max(errors),
        "max_independent_camera_centre_error_scene_units": max(
            dist(pose.translation, centre)
            for pose, centre in zip(revised.poses, CENTRES, strict=True)
        ),
        "max_reprojection_px": max(max(t.point.reprojection_px) for t in revised.tracks),
        "images": [asdict(x) for x in images],
        "poses": [asdict(x) for x in revised.poses],
    }
    return initial, revised, media, calib, result


def _svg(cloud):
    def plot(x, y, z):
        return 250 + 11 * x - 11 * z, 360 - 13 * y + 10 * z

    dots = []
    for item in cloud.tracks:
        x, y = plot(*item.point.position)
        colour = "#1d756b" if len(item.pixels) == 3 else "#9aa39f"
        dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{colour}"/>')
    for i, pose in enumerate(cloud.poses, start=1):
        x, y = plot(*pose.translation)
        dots.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="#935ba9"/>'
            f'<text x="{x + (i - 2) * 25:.2f}" y="{y + 25:.2f}">C{i}</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="410" role="img" '
        'aria-label="Sparse cloud with three camera centres">'
        '<rect width="620" height="410" fill="#f4f5ef"/>'
        '<text x="24" y="34" fill="#24322b">Sparse cloud and camera centres · scene units</text>'
        + "".join(dots)
        + "</svg>"
    ).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    started = perf_counter()
    cpu_started = process_time()
    initial, revised, media, calib, result = execute()
    if (
        result["max_independent_point_error_scene_units"] > 0.01
        or result["max_independent_camera_centre_error_scene_units"] > 0.01
        or result["three_view_verified"] < 6
    ):
        raise SystemExit("authored fixture failed independent verification")
    result["compute_elapsed_s"] = perf_counter() - started
    result["compute_cpu_s"] = process_time() - cpu_started
    result["peak_rss_bytes"] = peak_rss_bytes()
    result["torch_version"] = str(torch.__version__)
    assets = {
        "pair.ply": initial.ply(),
        "refined.ply": revised.ply(),
        "cloud.svg": _svg(revised),
        "calibration.json": calib,
        **{f"view-{i}.png": body for i, body in enumerate(media, start=1)},
    }
    result["files"] = {
        name: {"sha256": sha256(body).hexdigest(), "bytes": len(body)}
        for name, body in assets.items()
    }
    assets["evidence.json"] = json.dumps(result, indent=2, sort_keys=True, allow_nan=False).encode()
    assets["index.html"] = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>P03 sparse reconstruction</title>'
        '<main style="max-width:65rem;margin:2rem auto;font-family:system-ui">'
        "<h1>P03 sparse reconstruction</h1><p>Authored procedural images. Coordinates use a "
        "one-baseline scene gauge with no physical scale.</p>"
        + "".join(
            f'<img src="view-{i}.png" width="290" alt="Authored view {i}"> ' for i in (1, 2, 3)
        )
        + '<p><img src="cloud.svg" alt="Sparse cloud and three estimated camera centres"></p>'
        + f"<p>{result['initial_tracks']} initial points, {result['three_view_verified']} "
        "verified through the third view.</p>"
        '<p><a href="evidence.json">Validation and file digests</a> · '
        '<a href="pair.ply">Two-view cloud</a> · <a href="refined.ply">Refined cloud</a></p></main>'
    ).encode()
    args.output.mkdir(parents=False, exist_ok=False)
    for name, body in assets.items():
        (args.output / name).write_bytes(body)
    print(json.dumps({k: v for k, v in result.items() if k not in {"poses", "images", "files"}}))


if __name__ == "__main__":
    main()
