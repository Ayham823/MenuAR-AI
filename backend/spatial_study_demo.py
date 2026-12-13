"""Serve a disposable authored P03 study from its canonical local research scope."""

import argparse
import json
import socket
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

import torch
import uvicorn

from ai.contracts.capture import CaptureEvent, ImageGrid
from ai.incremental_fixture import authored_views
from ai.multiview_fixture import F, H, W
from backend.app import create_app, prepare
from backend.services import Service
from backend.settings import Settings
from backend.spatial_study import Asset, StudyRelease, View, run_study
from backend.stage09_demo import fixture_grant
from backend.stage09_worker import pin, upload_command
from backend.wire import canonical, record_packet


def build(root, origin):
    """Create an authored session and publish the same artifacts used by the private viewer."""
    torch.set_num_threads(1)
    root.mkdir(exist_ok=False)
    settings = Settings(root, workspace_origin=origin)
    service = Service(settings, prepare(settings))
    research = fixture_grant(service, "research", "development")
    control = fixture_grant(service, "control", "administration")
    settings = replace(
        settings, workspace_research=research.reader, workspace_control=control.reader
    )
    payloads, _ = authored_views()
    calibration = canonical(
        {
            "model": "rectified-pinhole",
            "width": W,
            "height": H,
            "fx": F,
            "fy": F,
            "cx": W / 2,
            "cy": H / 2,
        }
    ).encode("ascii")
    now = datetime.now(UTC)

    def stage(records):
        session = records.create_session({"label": "P03 authored multiperspective evidence"})["id"]
        cal = pin(records.upload(upload_command(calibration, kind="manifest")))
        views = []
        for i, body in enumerate(payloads, start=1):
            ref = pin(records.upload(upload_command(body, kind="image", mime="image/png")))
            event = CaptureEvent(session, uuid4().hex, i, now, ref, ImageGrid(W, H))
            records.submit_image(session, record_packet("e01.input", event))
            views.append(
                View(
                    capture_id=event.image_id,
                    original_sha256=ref.sha256,
                    calibration=Asset(identifier=cal.identifier, sha256=cal.sha256),
                )
            )
        return {
            "session": session,
            "operator": records.identity,
            "views": [view.model_dump() for view in views],
        }

    staged = service.write(research.operator, research.scope, "p03.fixture", uuid4().hex, {}, stage)
    release = StudyRelease(
        schema_id="menuar.p03.study-release.v1",
        study_id=uuid4().hex,
        scope=research.scope,
        classification="authored_synthetic",
        rights_receipt_sha256=sha256(b"MenuAR P03 authored fixture").hexdigest(),
        reviewer="Repository authored fixture",
        custodian="Disposable local study",
        issued_at=now,
        expires_at=now + timedelta(hours=1),
        retain_until=now + timedelta(days=1),
        **staged,
    )
    digest = sha256(release.model_dump_json().encode("utf-8")).hexdigest()
    receipt = run_study(service, research.operator, release, digest, authored=True)
    return settings, receipt, release, research.operator


def serve(output):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        settings, receipt, _, _ = build(output, origin)
        app = create_app(settings)
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        )

        def stop_on_closure():
            sys.stdin.read()
            server.should_exit = True

        Thread(target=stop_on_closure, daemon=True).start()
        print(
            json.dumps(
                {
                    "origin": origin,
                    "study_path": "/ai/studio/spatial-studies/" + receipt["study_id"],
                }
            ),
            flush=True,
        )
        server.run(sockets=[listener])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.output is not None:
        serve(args.output)
    else:
        with TemporaryDirectory(prefix="menuar-p03-authored-") as directory:
            serve(Path(directory) / "state")


if __name__ == "__main__":
    main()
