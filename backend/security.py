"""Browser protections that apply to every response, and rejection of foreign Host names."""

import json
from urllib.parse import urlsplit
from uuid import uuid4

MAX_TARGET_BYTES = 8192
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Pages set their own stricter-by-need Content-Security-Policy; it is never replaced here.
HEADERS = {
    b"content-security-policy": b"default-src 'none'; base-uri 'none'; form-action 'none'; "
    b"frame-ancestors 'none'",
    b"cross-origin-opener-policy": b"same-origin",
    b"cross-origin-resource-policy": b"same-origin",
    b"permissions-policy": b"camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    b"referrer-policy": b"no-referrer",
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
}


def local_host(value: bytes) -> bool:
    try:
        parsed = urlsplit("//" + value.decode("ascii"))
        return (
            parsed.hostname in LOCAL_HOSTS
            and parsed.username is None
            and not (parsed.path or parsed.query or parsed.fragment)
            and (parsed.port is None or parsed.port > 0)
        )
    except (UnicodeError, ValueError):
        return False


class SecurityBoundary:
    """``local_only`` is set for workspaces with a loopback origin; it blocks DNS rebinding."""

    def __init__(self, app, local_only: bool):
        self.app = app
        self.local_only = local_only

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def protect(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend(item for item in HEADERS.items() if item[0] not in present)
                message = {**message, "headers": headers}
            await send(message)

        target = len(scope.get("raw_path") or scope["path"].encode()) + len(scope["query_string"])
        hosts = [value for name, value in scope["headers"] if name.lower() == b"host"]
        if target > MAX_TARGET_BYTES:
            await self._refuse(protect, 414, "request_target_too_long")
        elif self.local_only and (len(hosts) != 1 or not local_host(hosts[0])):
            await self._refuse(protect, 403, "host_not_allowed")
        else:
            await self.app(scope, receive, protect)

    @staticmethod
    async def _refuse(send, status: int, code: str) -> None:
        request_id = uuid4().hex
        body = json.dumps({"error": {"code": code, "request_id": request_id}}).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-request-id", request_id.encode()),
        ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
