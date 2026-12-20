# Development and testing runbook

Start each task from the same accepted commit in a local Git checkout. Keep the checkout, Python environment, browser binaries, credentials, writable store and scratch local to the device. Follow the [onboarding guide](MULTI-DEVICE.md) for a second computer. The checkout's source stays portable through Git and the two dependency locks.

From the checkout root with the approved x64 Python 3.12, uv 0.13.0, and Node 22.17.1:

~~~text
uv sync --locked
uv lock --check
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync python -m unittest discover -s tests -v
npm --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm --prefix frontend run browser:install
uv run --locked --no-sync node --test --test-concurrency=1 frontend/tests/stage07.test.mjs frontend/tests/stage09.test.mjs frontend/tests/spatial-study.test.mjs
~~~

CPU tests use the locked dev NumPy for GLB/USDZ packaging. Pull requests and manual
runs also check surface reconstruction on Ubuntu with synthetic inputs. To reproduce
that profile in a separate checkout, run:

~~~text
uv sync --locked --group engines
uv run --locked --no-sync python -c "import cv2, fast_simplification, numpy, pycolmap, scipy, skimage, xatlas"
uv run --locked --no-sync python -m unittest discover -s tests -p "test_surface.py" -v
~~~

The USD SDK validator remains optional. The container probe compares the task queue,
AI Evolution anchors and delivery versions to this checkout before and after restart.
A main push runs a smaller subset including CPU packaging.

The test environment includes the locked dev group for both Ruff and TestClient's httpx. On Ubuntu, use the approved existing browser system dependencies or the documented browser:install:linux command on an authorized runner. The local command and CI run Stage 07, Stage 09 and the authored spatial study serially. Set MENUAR_TEST_PYTHON to the absolute locked Python executable when PATH is ambiguous. Use a fresh MENUAR_SCREENSHOTS directory for evidence. The browser binaries can live in the device-local PLAYWRIGHT_BROWSERS_PATH.

For the preview run `uv run --locked --no-sync python -m frontend.demo` and use the printed loopback origin for **Research & AI Platform** and **Master Control Center**. With the `--stage09` flag the preview builds the richer synthetic lineage fixtures. The browser uses server-owned local grants. Keep one process per writable development store. The previews are direct loopback, and the two surfaces and grant boundaries remain in effect.

Keep logs, generated meshes and screenshots in a per-run ignored path. Preserve reviewed evidence in an authorized evidence location. Keep requirements and dependency changes in separately reviewed commits and run the exact-head workflow after updating a PR.
