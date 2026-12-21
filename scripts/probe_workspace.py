"""Smoke-test a disposable local workspace from a second process."""

import argparse
import json
import re
from base64 import b64encode
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from scripts.levels import load
from scripts.resume import PINS, parse_queue


def check_catalog(control, evolution, backup):
    """Compare the running image with the host checkout, including after restart."""
    queue = Path(__file__).resolve().parents[1] / "NEXT_WORK.md"
    rows = parse_queue(queue.read_text("utf-8"))
    levels = load()
    deliveries = json.loads(PINS.read_text("utf-8"))["deliveries"]
    if not rows or not levels or not deliveries:
        raise RuntimeError("Checkout catalog is empty")
    for row in rows:
        if f'aria-label="{row["id"]} open pull requests on GitHub"' not in control:
            raise RuntimeError(f"Missing Control task {row['id']}")
    for ident in levels:
        if evolution.count(f'id="level-{ident}"') != 1:
            raise RuntimeError(f"Missing or duplicate AI Evolution level {ident}")
    for delivery in deliveries:
        if f"<th scope='row'>{delivery['version']}</th>" not in backup:
            raise RuntimeError(f"Missing delivery {delivery['version']}")


def check_sources(page):
    root = Path(__file__).resolve().parents[1]
    sources = sorted((root / "evaluation").glob("*/*.json"))
    if not sources:
        raise RuntimeError("Missing source reports in checkout")
    for source in sources:
        relative = source.relative_to(root).as_posix()
        if f"<code>{relative}</code>" not in page:
            raise RuntimeError(f"Missing source report {relative}")


def smoke(port):
    origin = f"http://127.0.0.1:{port}"
    http = build_opener(ProxyHandler({}))
    deadline = monotonic() + 60
    while True:
        try:
            with http.open(origin + "/health/ready", timeout=3) as response:
                if json.load(response) == {"status": "ready"}:
                    break
        except (OSError, URLError):
            pass
        if monotonic() >= deadline:
            raise RuntimeError("Workspace readiness deadline exceeded")
        sleep(0.3)
    with http.open(origin + "/ai/studio/pair-check", timeout=5) as response:
        page = response.read().decode()
    context = re.search(r'data-context="([a-f0-9]{32})"', page)
    if context is None or "Check a food photo pair" not in page:
        raise RuntimeError("Research workspace did not open")
    with http.open(origin + "/control", timeout=5) as response:
        control = response.read().decode()
        if "Master Control Center" not in control:
            raise RuntimeError("Control Center did not open")
    with http.open(origin + "/ai/evolution", timeout=5) as response:
        evolution = response.read().decode()
    with http.open(origin + "/control/backup", timeout=5) as response:
        check_catalog(control, evolution, response.read().decode())
    with http.open(origin + "/control/datasets", timeout=5) as response:
        check_sources(response.read().decode())
    inputs = [
        {
            "width": 64,
            "height": 64,
            "pixels": b64encode(
                bytes((x * y + weight * x + 11 * y) % 256 for y in range(64) for x in range(64))
            ).decode("ascii"),
        }
        for weight in (3, 5)
    ]
    endpoint = origin + "/api/v1/workspace/research/capture-pair"
    request = Request(
        endpoint,
        method="POST",
        data=json.dumps({"views": inputs}).encode("ascii"),
        headers={"Content-Type": "application/json", "X-Workspace-Context": context[1]},
    )
    with http.open(request, timeout=25) as response:
        result = json.load(response)
    if result["calibration"] != "unverified" or len(result["views"]) != 2:
        raise RuntimeError("Capture worker did not return the expected receipt")
    try:
        http.open(
            Request(origin + "/ai/studio", headers={"Origin": "https://elsewhere.invalid"}),
            timeout=5,
        )
    except HTTPError as error:
        if error.code != 403:
            raise
    else:
        raise RuntimeError("Foreign browser origin was accepted")
    print("Research, Control, isolated capture worker and foreign-origin rejection verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    smoke(parser.parse_args().port)
