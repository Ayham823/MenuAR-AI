"""Start both MenuAR workspaces on localhost with a dedicated persistent store."""

import argparse
import json
import secrets
import socket
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from threading import Thread
from uuid import uuid4

import uvicorn

from backend.access import ID, Principal, provision
from backend.app import create_app, prepare
from backend.database import transaction
from backend.settings import Settings, WorkspaceGrant
from frontend.catalog import AUDIENCE, Platform

PORT = 8765
MARKER = "launcher-identity.json"
PLATFORMS = (Platform.RESEARCH, Platform.CONTROL)


def identity_document(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    marker = root / MARKER
    if any(path.is_symlink() or path.is_junction() for path in (root, marker)):
        raise ValueError("Workspace directory or identity record is a link")
    if not marker.exists():
        if any(root.iterdir()):
            raise ValueError("Use an empty directory or an existing launcher-owned workspace")
        values = {
            str(platform): {"identity": uuid4().hex, "scope": uuid4().hex} for platform in PLATFORMS
        }
        with marker.open("x", encoding="ascii") as stream:
            json.dump(values, stream)
        return values
    with marker.open("rb") as stream:
        payload = stream.read(1025)
    if len(payload) > 1024:
        raise ValueError("Invalid workspace identity record")
    records = json.loads(payload)
    if not isinstance(records, dict) or set(records) != set(map(str, PLATFORMS)):
        raise ValueError("Invalid workspace identity record")
    ids = []
    for record in records.values():
        if (
            not isinstance(record, dict)
            or set(record) != {"identity", "scope"}
            or any(
                not isinstance(value, str) or not ID.fullmatch(value) for value in record.values()
            )
        ):
            raise ValueError("Invalid workspace identity record")
        ids.extend(record.values())
    if len(set(ids)) != len(ids):
        raise ValueError("Local workspace identities and scopes must be distinct")
    return records


def open_settings(root: Path, port: int) -> tuple[Settings, tuple[str, str]]:
    identities = identity_document(root)
    settings = Settings(root=root, workspace_origin=f"http://127.0.0.1:{port}")
    prepare(settings)
    grants = []
    with transaction(settings.database, write=True) as connection:
        for platform in PLATFORMS:
            ids = identities[str(platform)]
            audience, purpose = AUDIENCE[platform]
            token = secrets.token_urlsafe(32)
            provision(
                connection,
                Principal(ids["identity"], ids["scope"], audience, purpose, "reader"),
                token,
            )
            grants.append(WorkspaceGrant(ids["scope"], token))
    research, control = grants
    return replace(settings, workspace_research=research, workspace_control=control), (
        research.token,
        control.token,
    )


def close_settings(settings: Settings, tokens: tuple[str, str]) -> None:
    with transaction(settings.database, write=True) as connection:
        connection.executemany(
            "UPDATE grants SET active = 0 WHERE token_sha256 = ?",
            ((sha256(token.encode("ascii")).hexdigest(),) for token in tokens),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path(".local/menuar-workspace"))
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--stdio-shutdown", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be in 1024–65535")
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", args.port))
            settings, tokens = open_settings(args.state, args.port)
            try:
                server = uvicorn.Server(
                    uvicorn.Config(
                        create_app(settings),
                        host="127.0.0.1",
                        port=args.port,
                        access_log=False,
                        proxy_headers=False,
                        log_level="warning",
                    )
                )
                if args.stdio_shutdown:

                    def end_on_eof():
                        sys.stdin.buffer.read()
                        server.should_exit = True

                    Thread(target=end_on_eof, daemon=True).start()
                print(f"Research & AI  {settings.workspace_origin}/ai/studio", flush=True)
                print(f"Control Center {settings.workspace_origin}/control", flush=True)
                server.run(sockets=[listener])
            finally:
                close_settings(settings, tokens)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Workspace startup blocked. {error}\n")


if __name__ == "__main__":
    main()
