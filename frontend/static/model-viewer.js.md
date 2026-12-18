# Saved 3D model viewer

Draws saved packages from `/ai/models/<id>/points` on a canvas: the main viewer on 3D & AR (drag, pinch or arrow keys to turn, wheel, pinch or +/− to zoom, reset, turntable) and small thumbnails on result cards that load when visible. Point packages are shown as packaged; the view is framed on the bulk of the points, and every point is still drawn. Textured surface packages (`representation: textured_mesh`, made by [`scripts.surface`](../../scripts/surface.py.md)) are drawn from their own hash-checked GLB with WebGL 2: photo texture, smooth normals and a soft key light, seen from above by default; the ambient occlusion map of `colmap-surface-v2` packages darkens creases and the side walls (the roughness map is used by phone AR viewers only).

See the [workspace runbook](../README.md) for verification commands.
