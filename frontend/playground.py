"""Local comparison history, original inputs and single-model phone sessions."""

import json
from hashlib import sha256
from html import escape
from threading import Lock
from uuid import UUID

from fastapi import Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from backend.errors import Fault
from backend.level_generation import GenerationBusy
from backend.playground import RUNS
from frontend.access import read
from frontend.catalog import Platform
from scripts import phone_ar

LOCK = Lock()


def stop(state):
    server = getattr(state, "trial_server", None)
    if server:
        server.shutdown()
        server.server_close()
        state.trial_server = None
        state.trial_share = None


def switch(state, ident):
    with LOCK:
        if not ident:
            stop(state)
            return
        saved = list(state.ar_models) + list(state.playground.entries())
        entry = next((item for item in saved if item.ident == ident), None)
        host = phone_ar.guess_lan_address()
        if not entry or not host:
            raise Fault(409, "model_or_private_wifi_unavailable")
        stop(state)
        try:
            server, share, _ = phone_ar.start([entry], host, 0, 15, lan=True)
        except (OSError, ValueError) as exc:
            raise Fault(409, "phone_share_unavailable") from exc
        state.trial_server = server
        state.trial_share = share


def button(model_id, share):
    ident = escape(model_id, quote=True)
    qr = share.model_qr(model_id) if share and not share.expired() else None
    if qr:
        return f'<div class="qr-code">{qr[1]}</div><button class="button" data-share="">Stop sharing</button>'
    return (
        f'<button class="button button--secondary" data-share="{ident}">Share in AR · QR</button>'
    )


def photo(request: Request, ident: UUID, index: int):
    read(request, Platform.RESEARCH, lambda *_: None, require_context=False)
    if getattr(request.app.state, "playground", None) and 0 <= index < 24:
        folder = RUNS / ident.hex
        path = folder / "original" / f"{index:02d}.jpg"
        if path.is_file() and (folder / "trial.json").is_file():
            raw = path.read_bytes()
            photos = json.loads((folder / "trial.json").read_bytes())["photos"]
            if index < len(photos) and sha256(raw).hexdigest() == photos[index]["sha256"]:
                return Response(raw, media_type="image/jpeg")
    raise Fault(404, "photo_unavailable")


async def command(request: Request):
    read(request, Platform.RESEARCH, lambda *_: None)
    state = request.app.state
    lab = getattr(state, "playground", None)
    if lab is None or lab.read_only:
        raise Fault(409, "playground_disabled")
    data = await request.json()
    if not isinstance(data, dict):
        raise Fault(422, "invalid_request")
    try:
        if "share" in data:
            await run_in_threadpool(switch, state, data["share"])
        else:
            await run_in_threadpool(state.playground.submit, data.get("photos"), data.get("levels"))
    except GenerationBusy as exc:
        raise Fault(409, "generation_busy") from exc
    except ValueError as exc:
        return JSONResponse({"message": str(exc)}, 422)
    return JSONResponse({"ok": True})
