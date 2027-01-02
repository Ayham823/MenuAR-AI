"""Smoke-test the built product without using a restaurant account or a fixed port."""

import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.product_server import API, create_app
from integration.e06.bridge import published_views, runtime

root = Path(__file__).resolve().parents[2]
runtime()
views = published_views()
if not views:
    raise RuntimeError("Empty E06 grid")
with tempfile.TemporaryDirectory(dir=root / ".local") as d:
    folder = Path(d)
    copy = folder / "ui"
    copy.mkdir()
    shutil.copyfile(root / ".local/product/ui/index.html", copy / "index.html")
    with TestClient(create_app(folder), base_url="http://127.0.0.1") as client:
        for url in ["/start?guided", "/sign-in", API + "/health"]:
            response = client.get(url)
            print(url, response.status_code)
            response.raise_for_status()
print("E06 verified:", len(views), "views")
