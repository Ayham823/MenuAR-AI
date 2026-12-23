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


def model_folders(args: argparse.Namespace) -> tuple[list[Path], str]:
    """3D package folders for the viewer and where they came from.

    Explicit flags win; otherwise ``<state>/ar-models``, then every delivery restored by
    ``scripts.sync_data`` (so restored packages show without flags).
    """
    if args.models:
        return [args.models], "--models"
    if (args.state / "ar-models").is_dir():
        return [args.state / "ar-models"], str(args.state / "ar-models")
    if args.phone_ar_models:
        return [args.phone_ar_models], "--phone-ar-models"
    from scripts.sync_data import DATA, active_model_dirs

    folders = active_model_dirs()
    local = DATA / "local-results"
    if local.is_dir() and not local.is_symlink() and not local.is_junction():
        folders.append(local)
    if folders:
        return folders, f"{DATA} (scripts.sync_data)"
    return [], "nowhere: run `python -m scripts.sync_data` after downloading the Drive folder"


def load_models(folders: list[Path]) -> list:
    """Verified packages of every folder; the first folder wins for a repeated id."""
    from frontend import models

    entries, seen = [], set()
    for folder in folders:
        for entry in models.load(folder):
            if entry.ident not in seen:
                seen.add(entry.ident)
                entries.append(entry)
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path(".local/menuar-workspace"))
    parser.add_argument("--port", type=int, default=PORT)
    sharing = parser.add_mutually_exclusive_group()
    sharing.add_argument(
        "--bread-ar",
        action="store_true",
        help="Share only the three matched bread packages on private Wi-Fi",
    )
    sharing.add_argument(
        "--phone-ar",
        action="store_true",
        help="also serve a read-only, token-guarded phone AR share on this computer's Wi-Fi address",
    )
    parser.add_argument("--phone-ar-host", help="private Wi-Fi address to bind (default: detected)")
    parser.add_argument("--phone-ar-port", type=int, default=8766)
    parser.add_argument("--phone-ar-models", type=Path, help="folder made by scripts.phone_ar")
    parser.add_argument(
        "--models",
        type=Path,
        help="folder of saved 3D packages from scripts.phone_ar for the 3D viewer "
        "(default: <state>/ar-models when it exists, else --phone-ar-models, else the "
        "deliveries restored by scripts.sync_data)",
    )
    parser.add_argument("--stdio-shutdown", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--enable-generation",
        action="store_true",
        help="allow local versioned reconstruction from approved photos",
    )
    parser.add_argument(
        "--view-saved-trials",
        action="store_true",
        help="include saved Playground packages without enabling generation",
    )
    args = parser.parse_args()
    if args.enable_generation:
        from importlib.metadata import PackageNotFoundError, version

        from backend.level_generation import ENGINE_VERSIONS

        try:
            installed = {name: version(name) for name in ENGINE_VERSIONS}
        except PackageNotFoundError:
            installed = {}
        if installed != ENGINE_VERSIONS:
            parser.error(
                "this generation version requires the locked engines group "
                "(uv sync --locked --group engines)"
            )
    if not 1024 <= args.port <= 65535:
        parser.error("port must be in 1024–65535")
    try:
        with socket.create_server(("127.0.0.1", args.port)) as listener:
            settings, tokens = open_settings(args.state, args.port)
            phone = None
            try:
                app = create_app(settings, enable_generation=args.enable_generation)
                folders, origin = model_folders(args)
                app.state.ar_models = load_models(folders)
                if args.view_saved_trials and not args.enable_generation:
                    from backend.playground import Playground

                    app.state.playground = Playground(None, read_only=True)
                if args.phone_ar or args.bread_ar:
                    from scripts import phone_ar

                    host = args.phone_ar_host or phone_ar.guess_lan_address()
                    if host is None:
                        raise ValueError("no private Wi-Fi address found; pass --phone-ar-host")
                    if args.bread_ar:
                        from frontend.models import bread_comparison

                        matched = bread_comparison(app.state.ar_models)
                        if not matched:
                            raise ValueError("Install the matched bread comparison first")
                        shared = matched[0]
                    else:
                        shared = phone_ar.catalog(
                            args.phone_ar_models
                            or args.models
                            or next(
                                (folder for folder in folders if folder.name != "local-results"),
                                None,
                            )
                        )
                    phone, app.state.phone_share, _ = phone_ar.start(
                        shared,
                        host,
                        args.phone_ar_port,
                        12 * 60,
                        lan=True,
                    )
                server = uvicorn.Server(
                    uvicorn.Config(
                        app,
                        host="127.0.0.1",
                        port=args.port,
                        access_log=False,
                        proxy_headers=False,
                        server_header=False,
                        limit_concurrency=64,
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
                print(f"3D packages    {len(app.state.ar_models)} from {origin}", flush=True)
                if phone is not None:
                    print(
                        f"Phone AR QR board {app.state.phone_share.url()}\n"
                        "WARNING: phone pages are reachable by devices on this Wi-Fi that have the "
                        "link (read-only, token-guarded, closes with the workspace).",
                        flush=True,
                    )
                    note = phone_ar.wsl_note(host)
                    if note:
                        print(f"NOTE: {note}", flush=True)
                server.run(sockets=[listener])
            finally:
                if phone is not None:
                    phone.shutdown()
                    phone.server_close()
                close_settings(settings, tokens)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Workspace startup blocked. {error}\n")


if __name__ == "__main__":
    main()
