# Video around a dish to linked photos

Prepares the input of [`scripts.outline_hull`](outline_hull.py.md) from a video and its mask video,
such as a uCO3D clip fetched with [`scripts.public_data`](public_data.py.md). Several threads make
the linking faster, so a repeat can differ slightly in its point count. Tests:
`tests/test_orbit_video.py`.
