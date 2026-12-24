"""Run a disposable two-workspace fixture on direct loopback with no browser credentials."""

import json
import os
import secrets
import socket
import sys
from base64 import b64decode
from hashlib import sha256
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

# A 120 x 90 drawing made for this fixture. It shows no food and no person.
PICTURE = b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVG"
    "ZIhlbXd7gYKBTmCNl4x9lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8"
    "fHx8fHx8fHx8fHx8fHx8fHx8fHz/wAARCABaAHgDASIAAhEBAxEB/8QAGgABAAIDAQAAAAAAAAAAAAAAAAIDAQQFBv/E"
    "AC4QAAIBAgQEBQMFAQAAAAAAAAABAgMRBBIhMRNBUWEFMlJxgSKh0RQjQlORsf/EABgBAQEBAQEAAAAAAAAAAAAAAAAB"
    "AgME/8QAGhEBAQEBAAMAAAAAAAAAAAAAAAERAgMhMf/aAAwDAQACEQMRAD8A9QADSAAAAAAV8elmy8WGa9rZtblhy5eH"
    "1ni3V+jLxM2+trmerZ8jfEl+11AAaYAAAAAAAAAAABgQhKrrrGHXmwMOSTsrt9FqyShVlyjFd3dl0IRgrRSSJDRTwJc6"
    "r+Eh+nX9k/8AS4jxIcXh5lntmy87EFfAlyqv5SZF06seUZLs7M2ANGqpK9ndS6PQkXyjGatJJoonCVLVXlD7ooAwndXR"
    "kAAAABhuyb6AIR4s7PyR37vobJXQjlpR6tXfyWEoAEK1WFClKpUdoxWoVVjcXDB0HUlrJ6Rj1Z5+hiKssROu5viXvcrx"
    "mKni67qT0W0Y9EYw28j0c85GLXpsJiY4mlmWklpJdGXnnsPXlh6qnD5XVHepVY1qanB3izj1zjUqYAMq15x4c1byS+zB"
    "bWjmpSXO10Uxd4p9UVGQAAIzV4SXYkALqbvTi+yJFOHlZOm947excQYbSTbdktW2eb8Tx7xlXLB2owf0rr3PQ16McRRl"
    "SqXyy3s7Hncd4ZWwl5L9yl6ktvc6ePN9pWkXYbeRSXYbeR3rK82sFinhqmutOXmXTuaptYXBVMRr5afqfP2MXM9q7aak"
    "k07p6poyQo0o0KSpwvZdWTPO2xJ2i30RrU9KcfYsxEvpUFvL/nMiWIAAAAAItO6lF2kti+nUVRdJLdPkVEXG7TTaa2aA"
    "2gURrSjpOOZeqP4LI1YT8sk+xBzcd4PCrephrQnzj/F/g5dChVjWlSlTkqnptqepFle9tdrm55LJhjn4Xw2MLTr2lL08"
    "l+ToAjKpCHmkl2M22iRCpUVNa6t7JbsrlWlLSnGy9UvwQUbNttuT3bGDKu25S8z+3YyAAAAAAAAAAMOMZbpMyAI5EtnJ"
    "e0mLS/sn/pIARyJ7uT95MKMY7JIkAAAAAAAAAP/Z"
)
# What each version of an authored run records: a reason it failed, or None for a 3D package.
RUNS = (
    {"colmap-sparse-v1": None, "colmap-food-pre-v1": None, "colmap-surface-v1": "no_surface"},
    {"colmap-sparse-v1": "no_registered_model", "colmap-surface-v2": "no_registered_model"},
    {"colmap-sparse-v1": "insufficient_geometry"},
    {"colmap-surface-v1": "engine_error"},
    {"colmap-food-pre-v1": "mask_error", "colmap-sparse-v1": "no_registered_model"},
    {"colmap-surface-v2": "timeout"},
    {"colmap-sparse-v1": "no_registered_model"},
    {"colmap-surface-v1": "no_surface", "colmap-surface-v2": "no_surface"},
)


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


def demo_trials(root: Path, points: tuple):
    """Authored Playground runs in the temporary store, for ``--authored-trials``.

    They only fill the page: no engine ran, every record and model says that it is authored, and
    the attached runner refuses to start a comparison.
    """
    from backend import playground as runner
    from backend.level_generation import GenerationBusy
    from frontend import playground as routes
    from scripts.phone_ar import package

    class Authored(runner.Playground):
        def submit(self, photos=None, levels=None):
            raise GenerationBusy

    runner.RUNS = routes.RUNS = root / "playground"
    lab = Authored(None)
    cloud, colors, name, body = points
    seen = sha256(PICTURE).hexdigest()
    for number, plan in enumerate(RUNS, 1):
        ident = f"{number:032x}"
        folder = runner.RUNS / ident
        photos = []
        for kind in ("original", "input"):
            (folder / kind).mkdir(parents=True)
        for index in range(4 + number):
            for kind in ("original", "input"):
                (folder / kind / f"{index:02d}.jpg").write_bytes(PICTURE)
            photos.append({"name": f"{index:02d}.jpg", "sha256": seen, "input_sha256": seen})
        trials = {}
        for step, (level, reason) in enumerate(plan.items(), 1):
            trial = {"commit": runner.VERSIONS[level], "status": "failed", "reason": reason}
            trial |= {"seconds": 0.0, "metrics": {}, "options": {"source": "authored fixture"}}
            if reason is None:
                kept = cloud[::step], colors[::step]
                manifest = package(
                    None,
                    folder / level / runner.model_dir(level),
                    ident=f"trial-{ident}-{level}",
                    title=f"Authored run {number}, {level}",
                    data_class="synthetic",
                    representation="sparse_points",
                    source="frontend.demo --authored-trials (backend.spatial_study_demo)",
                    note="Authored synthetic points for interface checks. Not food, and not made "
                    "by the version that this record names.",
                    level=level,
                    keep=1.0,
                    points=(*kept, name, body),
                )
                trial |= {"status": "succeeded", "model": manifest["id"], "reason": None}
                trial |= {"files": manifest["files"], "metrics": {"points": len(kept[0])}}
            trials[level] = trial
        record = {
            "id": ident,
            "created": f"2026-12-01T10:{60 - number}:00+00:00",
            "dish": f"Authored fixture {number}",
            "photos": photos,
            "environment": {},
            "trials": trials,
        }
        runner.save(folder, record)
        # The page lists runs by the time of their record, newest first.
        os.utime(folder / "trial.json", (1_790_000_000 - number, 1_790_000_000 - number))
    return lab


def demo_models(root: Path, points: tuple | None) -> list:
    """Saved 3D packages for the viewer: ``--models DIR`` and/or the authored L05 package.

    ``--authored-model`` packages the authored synthetic P03 study (level L05) into the
    temporary store; it is labelled synthetic and never stands in for food.
    """
    from frontend import models

    entries = []
    if "--models" in sys.argv:
        entries += models.load(Path(sys.argv[sys.argv.index("--models") + 1]))
    if "--authored-model" in sys.argv:
        from scripts.phone_ar import package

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
            points=points,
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
        points = None
        if {"--authored-model", "--authored-trials"} & set(sys.argv):
            from scripts.phone_ar import authored_study_points

            points = authored_study_points()
        app.state.ar_models = demo_models(root, points)
        report("models_attached", models=len(app.state.ar_models))
        if "--authored-trials" in sys.argv:
            app.state.playground = demo_trials(root, points)
            report("trials_attached", runs=len(RUNS))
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
