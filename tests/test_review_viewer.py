"""Review launcher HTTP method guard tests."""

import unittest

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from scripts.review_viewer import ReadOnlyHTTP


class ReviewViewerTests(unittest.TestCase):
    def test_read_only_http_guard(self):
        calls = []

        async def endpoint(request):
            calls.append(request.method)
            return PlainTextResponse("fixture")

        app = Starlette(routes=[Route("/", endpoint, methods=["GET", "POST"])])
        with TestClient(ReadOnlyHTTP(app)) as client:
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.head("/").status_code, 200)
            for method in ("POST", "PATCH", "PUT", "DELETE", "OPTIONS"):
                self.assertEqual(client.request(method, "/").status_code, 405)
        self.assertEqual(calls, ["GET", "HEAD"])
