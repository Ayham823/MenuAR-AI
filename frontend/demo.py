"""Run a disposable two-workspace fixture on direct loopback with no browser credentials."""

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
from backend.settings import Settings, WorkspaceGrant
from frontend.catalog import AUDIENCE, Platform

LABELS = {
    Platform.RESEARCH: ("Synthetic multi-view capture", "Synthetic scale reference"),
    Platform.CONTROL: (
        "Synthetic plate capture",
        "Synthetic scale check",
        "Synthetic intake rehearsal",
    ),
}


def grant_fixture(service: Service, platform: Platform) -> WorkspaceGrant:
    audience, purpose = AUDIENCE[platform]
    scope, identity = uuid4().hex, uuid4().hex
    operator_token, reader_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with transaction(service.settings.database, write=True) as connection:
        provision(
            connection, Principal(identity, scope, audience, purpose, "operator"), operator_token
        )
        provision(connection, Principal(identity, scope, audience, purpose, "reader"), reader_token)
    for label in LABELS[platform]:
        command = {"label": label}
        service.write(
            operator_token,
            scope,
            "stage07-fixture",
            uuid4().hex,
            command,
            lambda records: records.create_session(command),
        )
    # Only the read grant is assigned to the local workspace.
    return WorkspaceGrant(scope, reader_token)


def main() -> None:
    with TemporaryDirectory(prefix="menuar-stage07-") as temporary, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        root = Path(temporary)
        if "--stage09" in sys.argv:
            from backend.stage09_demo import FIXTURE_BYTES, build

            root = root / "integration"
            storage = Settings(root, max_committed_bytes=FIXTURE_BYTES)
            fixture = build(storage, project_evaluation=True)
            research, control = fixture.research.reader, fixture.control.reader
        else:
            storage = Settings(root)
            service = Service(storage, prepare(storage))
            research = grant_fixture(service, Platform.RESEARCH)
            control = grant_fixture(service, Platform.CONTROL)
        settings = Settings(
            root,
            max_committed_bytes=storage.max_committed_bytes,
            workspace_origin=origin,
            workspace_research=research,
            workspace_control=control,
        )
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
        print(json.dumps({"origin": origin}), flush=True)
        server.run(sockets=[listener])


if __name__ == "__main__":
    main()
