# COLMAP sparse reconstruction v1 — Windows browser smoke

Run `22d0af90ceed490d87f9b4c4815386c4` passed the opt-in local Research workflow on
Windows with Python 3.12, PyCOLMAP 4.2.1 and Pillow 13.0.0. Chromium selected
the photos, submitted the versioned recipe, opened the persistent result page
and rendered the packaged point cloud. It checked the original photos and
prepared images, and downloaded the GLB. This used one formerly recorded
public food subject, so it measures end-to-end feasibility.

## Inputs and recipe

- Subject `dish_1550710715`, camera A from [Nutrition5k](https://github.com/google-research-datasets/Nutrition5k),
  Thames et al., CVPR 2021. Data licensed CC BY 4.0. The source stream is
  [camera_A.h264](https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/imagery/side_angles/dish_1550710715/camera_A.h264).
- Source stream SHA-256 `ce0a27c9ed220256c0a5860ec4115682f6cf40597754bbe9e474eccf6fb7ba7a`, matching the archived L14 record.
- OpenCV 4.12.0 decoded frames 24, 28, …, 76 with zero-based indices. The
  uploader received JPEG derivatives encoded at quality 95. The run preserves
  those exact input bytes and a digest of each JPEG passed to the engine.
- Version `colmap-sparse-v1`, same-camera SIMPLE_RADIAL, exhaustive SIFT, CPU
  profile, feature scale limit 1200, SIFT `max_num_features=2048`. The source
  hash of `scripts/engines.py` for this run is
  `550d5d487538eaf8a1a986df4f91a6528bff2bcbf07f829cd775c84fa9a681d4`.

| Field | Observation |
| --- | --- |
| Registered views in selected model | 14 of 14 |
| Sparse points | 2,763 before display trimming, 2,707 in the package |
| Mean reprojection error | 0.67525 px |
| Local processing and packaging | 87.98 s |
| GLB | 520,764 bytes, SHA-256 `a822a495ec65352fa732f39f4bc82ed23146c7d92510b79962c526da99665a29` |
| USDZ | 1,215,296 bytes, SHA-256 `8d8419f7e508d4a636ae932914788725959adedee94b79380646c1ef2ee651a4` |

An earlier oversized request was rejected before creating a run. In separate
trials the Windows PLY header initially prevented packaging after the engine
had reconstructed points, and the local failure receipts were retained. The PLY regression test checks CRLF headers
and an untouched binary vertex payload.

Use the [workspace instructions](../../docs/handoff/MVP_WORKSPACE.md#versioned-reconstruction-on-windows-or-linux)
to repeat the test. This run uses a subset of one camera's sequence. Archived L14
uses multiple cameras and 143 images, so these metrics do not establish a
paired improvement. Plate or rig points may be present. Orientation, food
surface accuracy, physical scale and native phone placement remain unverified.
