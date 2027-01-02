"""A page on this computer on which a person accepts or corrects drafted food outlines.

    python -m evaluation.product.outline_review <drafts JSON> <review JSON> [<photo folder>=<tag>...]

Opens on http://127.0.0.1:5197 and nowhere else. Every answer is saved at once into the review file;
drafts and photos are only read. With photo folders the page also asks, photo by photo, whether the
food is cut off. The results of the automatic checks are not shown, so that they cannot lead anyone.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

import numpy as np

PORT = 5197
ANSWERS = {"outlines": ("accepted", "corrected", "unsure"), "cut": ("cut", "whole", "unsure")}


def handles(points, tolerance: float = 1.2) -> list:
    """Fewer points for the same outline, so that a person can drag them."""
    import cv2

    line = np.round(np.array(points) * 1.0, 1).astype(np.float32)
    return cv2.approxPolyDP(line, tolerance, True)[:, 0].round(1).tolist()


class Review:
    def __init__(self, drafts: Path, target: Path, folders: dict[str, Path]):
        data = drafts.read_bytes()
        self.drafts, self.target, self.lock = json.loads(data), target, Lock()
        self.photos = {k: Path(e["path"]) for k, e in self.drafts["photos"].items()}
        every = [(tag + p.stem, p) for tag, f in folders.items() for p in sorted(f.glob("*.jpg"))]
        self.photos.update(every)
        # mixed order, the same each time: neighbours in a walk look alike
        every.sort(key=lambda e: sha256(e[0].encode()).digest())
        self.task = {
            "outlines": [
                {"key": k, "food": handles(e["food"])} for k, e in self.drafts["photos"].items()
            ],
            "photos": [{"key": k} for k, _ in every],
        }
        digest = sha256(data).hexdigest()
        self.saved = {
            "format": "menuar.outline-review.v1",
            "drafts_sha256": digest,
            "outlines": {},
            "cut": {},
        }
        if target.is_file():
            self.saved = json.loads(target.read_bytes())
            if self.saved["drafts_sha256"] != digest:
                raise SystemExit("this review belongs to other drafts")

    def save(self, body: dict) -> dict:
        kind, key, answer = body["kind"], body["key"], body["answer"]
        if answer not in ANSWERS[kind] or key not in {
            e["key"] for e in self.task["photos" if kind == "cut" else "outlines"]
        }:
            raise ValueError
        entry = {"answer": answer, "at": datetime.now(UTC).isoformat(timespec="seconds")}
        if kind == "outlines" and answer != "unsure":
            food = body["food"] if answer == "corrected" else self.drafts["photos"][key]["food"]
            food = np.array(food, float)
            if food.ndim != 2 or food.shape[1] != 2 or not 4 <= len(food) <= 5000:
                raise ValueError
            if not np.isfinite(food).all():
                raise ValueError
            entry["food"] = food.round(1).tolist()
        entry["photo_sha256"] = sha256(self.photos[key].read_bytes()).hexdigest()
        with self.lock:
            self.saved[kind][key] = entry
            draft = self.target.with_suffix(".tmp")
            draft.write_text(json.dumps(self.saved), "utf-8")
            os.replace(draft, self.target)
            return self.saved


def handler(review: Review, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    page = Path(__file__).with_suffix(".html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def send(self, data: bytes, kind: str, code: int = 200):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def ours(self) -> bool:
            origin = self.headers.get("Origin")
            good = self.headers.get("Host") in hosts
            return good and (origin is None or origin.removeprefix("http://") in hosts)

        def do_GET(self):  # noqa: N802
            key = self.path.removeprefix("/photo/")
            if not self.ours():
                self.send(b"", "text/plain", 403)
            elif self.path == "/":
                self.send(page, "text/html; charset=utf-8")
            elif self.path == "/data":
                data = {"task": review.task, "review": review.saved}
                self.send(json.dumps(data).encode(), "application/json")
            elif key in review.photos:
                self.send(review.photos[key].read_bytes(), "image/jpeg")
            else:
                self.send(b"", "text/plain", 404)

        def do_POST(self):  # noqa: N802
            size = int(self.headers.get("Content-Length") or 0)
            kind = self.headers.get("Content-Type")
            if not self.ours() or self.path != "/save" or kind != "application/json":
                return self.send(b"", "text/plain", 403)
            if size > 500_000:
                return self.send(b"", "text/plain", 413)
            try:
                saved = review.save(json.loads(self.rfile.read(size)))
            except (ValueError, KeyError, TypeError):
                return self.send(b"", "text/plain", 400)
            return self.send(json.dumps(saved).encode(), "application/json")

        def log_message(self, *_):
            pass

    return Handler


class Server(ThreadingHTTPServer):
    # Windows would let a second copy share the port, and the two would overwrite each other's answers
    allow_reuse_address = False


def main(argv=None) -> None:
    argv = argv or sys.argv[1:]
    folders = {}
    for item in argv[2:]:
        folder, tag = item.rsplit("=", 1)
        folders[tag] = Path(folder)
    review = Review(Path(argv[0]), Path(argv[1]), folders)
    try:
        server = Server(("127.0.0.1", PORT), handler(review, PORT))
    except OSError:
        raise SystemExit(f"already running: http://127.0.0.1:{PORT}") from None
    print(f"http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
