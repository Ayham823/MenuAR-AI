"""Run a disposable two-workspace fixture on direct loopback with no browser credentials."""

import json
import secrets
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, process_time
from uuid import uuid4

import uvicorn

from backend.access import Principal, provision
from backend.app import create_app, prepare
from backend.database import transaction
from backend.services import Service
from backend.settings import Settings, WorkspaceGrant
from frontend.catalog import AUDIENCE, Platform
from training.resources import peak_rss_bytes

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


def demo_models(root: Path) -> list:
    """Saved 3D packages for the viewer: ``--models DIR`` and/or the authored L05 package.

    ``--authored-model`` packages the authored synthetic P03 study (level L05) into the
    temporary store; it is labelled synthetic and never stands in for food.
    """
    from frontend import models

    entries = []
    if "--models" in sys.argv:
        entries += models.load(Path(sys.argv[sys.argv.index("--models") + 1]))
    if "--authored-model" in sys.argv:
        from scripts.phone_ar import authored_study_points, package

        folder = root / "ar-models"
        package(
            None,
            folder,
            ident="l05-authored-sparse",
            title="P03 authored sparse study, 5 views (level L05)",
            data_class="synthetic",
            representation="sparse_points",
            source="frontend.demo --authored-model (backend.spatial_study_demo)",
            note="Authored synthetic textured layers, not food. Physical scale unknown.",
            level="L05-p03-incremental-study",
            keep=1.0,
            points=authored_study_points(),
        )
        known = {entry.ident for entry in entries}
        entries += [entry for entry in models.load(folder) if entry.ident not in known]
    return entries


def main() -> None:
    started = monotonic()
    started_cpu = process_time()

    def report(phase: str, **fields) -> None:
        if "--fixture-diagnostics" in sys.argv:
            try:
                rss = peak_rss_bytes()
            except OSError:
                rss = None
            print(
                json.dumps(
                    {
                        "python_fixture_phase": phase,
                        "elapsed_ms": round(1000 * (monotonic() - started)),
                        "cpu_ms": round(1000 * (process_time() - started_cpu)),
                        "peak_rss_bytes": rss,
                        **fields,
                    }
                ),
                file=sys.stderr,
                flush=True,
            )

    report(
        "python_entry",
        version=".".join(map(str, sys.version_info[:3])),
        interpreter=Path(sys.executable).name,
        virtual_environment=sys.prefix != sys.base_prefix,
    )
    with TemporaryDirectory(prefix="menuar-stage07-") as temporary, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        root = Path(temporary)
        report("fixture_build_start")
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
        report("fixture_build_complete")
        settings = Settings(
            root,
            max_committed_bytes=storage.max_committed_bytes,
            workspace_origin=origin,
            workspace_research=research,
            workspace_control=control,
        )
        app = create_app(settings)
        app.state.ar_models = demo_models(root)
        report("models_attached", models=len(app.state.ar_models))
        server = uvicorn.Server(
            uvicorn.Config(
                app,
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
        report("app_constructed")
        print(json.dumps({"origin": origin}), flush=True)
        server.run(sockets=[listener])
        report("server_stopped")
    report("temporary_store_released")


if __name__ == "__main__":
    main()
