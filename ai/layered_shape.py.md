# Layered synthetic shape

`render(site, rotation)` traces the front surfaces of six textured layers in CPU Torch. The rotation maps camera axes to the scene. Pixels use P03's 320 × 240 pinhole grid and focal length 260. The first two cameras are one scene unit apart.

Outputs are the grayscale raster used by P03, a synthetic RGB illustration of the same rays and the reference camera depth at each pixel. A background ray has infinite depth. The layers are authored surfaces with a cut dome and a clipped edge. They have no physical dimensions, nutritional or real-food meaning. The texture volume uses a local seed.

Exercise with `python -m ai.view_trial <new-directory>` and the paired check in `tests/test_view_trial.py`. No images or render service are required.
