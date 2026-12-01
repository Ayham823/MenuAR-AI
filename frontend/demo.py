"""Run a disposable, loopback-only Stage 07 demo with synthetic records."""

import json
import secrets
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

import uvicorn

from backend.access import Principal, provision
from backend.app import create_app, prepare
from backend.database import transaction
from backend.services import Service
from backend.settings import Settings
from frontend.catalog import AUDIENCE, Platform

LABELS = {
    Platform.RESEARCH: ("Synthetic multi-view capture", "Synthetic scale reference"),
    Platform.CONTROL: (
        "Synthetic plate capture",
        "Synthetic scale check",
        "Synthetic intake rehearsal",
    ),
    Platform.RESTAURANT: ("Synthetic starter capture", "Synthetic seasonal dish"),
}


def grant_fixture(service: Service, platform: Platform, labels=(), *, role="operator", scope=None):
    audience, purpose = AUDIENCE[platform]
    principal = Principal(uuid4().hex, scope or uuid4().hex, audience, purpose, role)
    token = secrets.token_urlsafe(32)
    with transaction(service.settings.database, write=True) as connection:
        provision(connection, principal, token)
    for label in labels:
        command = {"label": label}
        service.write(
            token,
            principal.scope,
            "stage07-fixture",
            uuid4().hex,
            command,
            lambda records: records.create_session(command),
        )
    return {"platform": platform, "scope": principal.scope, "token": token}


def main() -> None:
    with TemporaryDirectory(prefix="menuar-stage07-") as temporary, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        settings = Settings(Path(temporary), workspace_origin=origin)
        service = Service(settings, prepare(settings))
        grants = {
            platform: grant_fixture(
                service,
                platform,
                labels,
                role="administrator" if platform is Platform.CONTROL else "operator",
            )
            for platform, labels in LABELS.items()
        }
        if "--stdio-shutdown" in sys.argv:
            grants["restaurantOther"] = grant_fixture(
                service, Platform.RESTAURANT, ("Synthetic second tenant",)
            )
            grants["controlReader"] = grant_fixture(
                service, Platform.CONTROL, role="reader", scope=grants[Platform.CONTROL]["scope"]
            )
        print(json.dumps({"origin": origin, "grants": grants}), flush=True)
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings),
                host="127.0.0.1",
                port=port,
                proxy_headers=False,
                access_log=False,
                log_level="warning",
            )
        )
        if "--stdio-shutdown" in sys.argv:

            def end_on_eof():
                sys.stdin.buffer.read()
                server.should_exit = True

            Thread(target=end_on_eof, daemon=True).start()
        server.run(sockets=[listener])


if __name__ == "__main__":
    main()
