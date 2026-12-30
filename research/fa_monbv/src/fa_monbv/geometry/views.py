"""NBV-02: degrees in/out, relative distances, Z up. No reference mesh."""
import numpy as np


def unit(v):
    v = np.asarray(v, dtype=float)
    if v.shape != (3,) or not np.isfinite(v).all():
        raise ValueError("Expected a finite 3-vector")
    length = np.linalg.norm(v)
    if not np.isfinite(length) or length == 0:
        raise ValueError("Invalid direction")
    return v / length


def pose(az, el, radius=1.0):
    """Camera center C and world-to-camera rotation R."""
    if not np.isfinite([az, el, radius]).all() or not (0 <= el <= 90 and radius > 0):
        raise ValueError("Invalid pose")

    a, e = np.deg2rad([0 if el == 90 else az % 360, el])
    u = np.array([np.cos(e)*np.cos(a), np.cos(e)*np.sin(a), np.sin(e)])
    if el == 90:
        u = np.array([0., 0., 1.])

    forward = -u
    right = np.array([-np.sin(a), np.cos(a), 0.])
    down = np.cross(forward, right)
    return radius * u, np.stack([right, down, forward])


def angles(position):
    x, y, z = unit(position)
    if z < 0:
        raise ValueError("Below the hemisphere")
    h = np.hypot(x, y)
    az = 0.0 if h == 0 else np.degrees(np.arctan2(y, x)) % 360
    return float(az), float(np.degrees(np.arctan2(z, h)))


def distance_deg(p, q):
    u, v = unit(p), unit(q)
    if np.linalg.norm(u - v) < 1e-14:
        return 0.0
    cosine = np.clip(u @ v, -1.0, 1.0)
    return float(np.degrees(np.arccos(cosine)))


def candidates(n, low=0., high=90., *, rings=None):
    """N rows of (azimuth, elevation). None selects Fibonacci."""
    if type(n) is not int or n < 1 or not 0 <= low < high <= 90:
        raise ValueError("Invalid count or elevation band")

    i = np.arange(n)
    if rings is None:
        z0, z1 = np.sin(np.deg2rad([low, high]))
        z = z0 + (z1 - z0) * (i + 0.5) / n
        el = np.degrees(np.arcsin(np.clip(z, 0, 1)))
        az = (i * 180 * (3 - np.sqrt(5))) % 360
    else:
        if type(rings) is not int or rings < 1 or n % rings:
            raise ValueError("Rings must divide n")
        cols = n // rings
        el = low + (high - low) * (i // cols + 0.5) / rings
        az = (i % cols) * 360.0 / cols

    return np.column_stack([az, el])


def project(points, center, rotation, width=640, height=480, hfov=70.):
    """Ideal pinhole. Return pixel coordinates and an in-frame mask."""
    if not np.isfinite([width, height, hfov]).all() or min(width, height) <= 0 or not 0 < hfov < 180:
        raise ValueError("Invalid image or FOV")
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("Expected finite N x 3 points")

    xyz = (p - center) @ rotation.T
    z = xyz[:, 2]
    front = z > 1e-9
    f = width / (2 * np.tan(np.deg2rad(hfov) / 2))
    uv = np.full((len(p), 2), np.nan)
    uv[front] = f * xyz[front, :2] / z[front, None] + [width/2, height/2]
    inside = front & (uv >= 0).all(axis=1) & (uv < [width, height]).all(axis=1)
    return uv, inside