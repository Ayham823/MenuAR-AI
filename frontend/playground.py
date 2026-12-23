"""Local comparison history, original inputs and single-model phone sessions."""

import json
from hashlib import sha256
from html import escape
from threading import Lock
from uuid import UUID

from fastapi import Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse

from backend.errors import Fault
from backend.level_generation import GenerationBusy
from backend.playground import BURGER, PROFILE, RUNS, VERSIONS
from frontend import views
from frontend.access import read
from frontend.catalog import Platform
from scripts import phone_ar
from scripts.playground_backup import BACKUPS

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


def card(level, trial, share, *, read_only=False):
    metric = trial.get("metrics", {})
    rows = "".join(
        f"<li>{label} · {value:.3g}</li>"
        for key, label in (
            ("registered", "Registered views"),
            ("points", "Points"),
            ("triangles", "Triangles"),
            ("mean_reprojection_px", "Reprojection error (px)"),
        )
        if isinstance(value := metric.get(key), (float, int))
    )
    usage = trial.get("resources")
    usage = usage if isinstance(usage, dict) else {}
    if isinstance(cpu := usage.get("cpu_seconds"), (float, int)):
        rows += f"<li>CPU time · {cpu:.1f} s</li>"
    if isinstance(peak := usage.get("peak_rss_bytes"), int):
        rows += f"<li>Peak memory · {peak / 2**20:.0f} MiB</li>"
    model = trial.get("model")
    action = ""
    if model:
        ident = escape(model, quote=True)
        action = (
            f'<a id="{ident}" class="card-action" href="/ai/3d-ar?model={ident}">Open in 3D</a>'
        )
        if not read_only:
            action += button(model, share)
    reason = trial.get("reason", "")
    if level == PROFILE and model:
        reason = "Estimated from manual landmarks on photo 1. Mirrored rear, display size only. Not a camera reconstruction. AR placement unverified."
    if reason == "no_registered_model":
        reason = "Camera poses could not be recovered. Capture more overlapping views."
    return f"""<article class="panel"><h3>{escape(level)}</h3><p>{escape(trial["status"])} · {escape(str(trial.get("seconds", "—")))} s</p>
    <p>{escape(str(reason))}</p><ul>{rows}</ul>{action}
    <details><summary>Settings and provenance</summary><pre>{escape(json.dumps(trial, indent=2))}</pre></details></article>"""


def page(request: Request):
    context = read(
        request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
    )
    state = request.app.state
    lab = getattr(state, "playground", None)
    if not lab:
        return HTMLResponse(
            views._layout(
                "AI Playground",
                "<p>Start the Windows workspace with start.ps1 to enable comparison.</p>",
                Platform.RESEARCH,
                active="evolution",
                context=context,
            )
        )
    share = getattr(state, "trial_share", None)
    if share and share.expired():
        with LOCK:
            if share is getattr(state, "trial_share", None):
                stop(state)
        share = None
    history = []
    for record in lab.history():
        ident = UUID(hex=record["id"]).hex
        photos = "".join(
            f'<a href="/ai/playground/photo/{ident}/{i}" target="_blank"><img loading="lazy" src="/ai/playground/photo/{ident}/{i}" alt="Original {i + 1}"></a>'
            for i in range(len(record["photos"]))
        )
        dish = record["dish"]
        profile = record["trials"].get(PROFILE, {})
        if str(profile.get("options", {}).get("source", "")).startswith("NU FOOD"):
            dish = "NU FOOD 360x10 · cheeseburger replica · CC BY-SA 4.0"
        trials = "".join(
            card(level, trial, share, read_only=lab.read_only)
            for level, trial in record["trials"].items()
        )
        backup = (
            "Verified backup created"
            if (BACKUPS / ident / "trial.json").is_file()
            else "Local record"
        )
        history.append(f"""<section class="panel"><h2>{escape(dish)} · {escape(record["created"][:19])} UTC</h2>
        <div class="bread-strip">{photos}</div><div class="result-grid">{trials}</div>
        <p class="hint">{backup}</p><details><summary>Run ID, inputs and environment</summary><pre>{escape(json.dumps({k: v for k, v in record.items() if k != "trials"}, indent=2))}</pre></details></section>""")
    from frontend.routes import html

    if lab.read_only:
        body = (
            "<h1>AI Playground</h1><p>Saved trials · read-only Docker workspace. "
            "Use the native Windows launcher for generation or phone sharing.</p>"
            "<h2>Experiment history</h2>"
            + ("".join(history) or "<p>No local trials available.</p>")
        )
        return html(
            views._layout(
                "AI Playground", body, Platform.RESEARCH, active="evolution", context=context
            )
        )

    choices = "".join(
        f'<label><input type="checkbox" name="engine" {"" if level == PROFILE else "checked"} value="{level}"> {level}</label>'
        for level in VERSIONS
    )
    available = "".join(
        f'<li><a href="/ai/3d-ar?model={escape(item.ident)}">{escape(item.title)}</a> {button(item.ident, share)}</li>'
        for item in state.ar_models
    )
    burger_ready = len(list(BURGER.glob("tray_*.jpeg"))) == 6
    body = f"""<h1>AI Playground</h1><p><a href="/ai/evolution">AI Development</a> · <a href="/ai/evolution#experiments">Research Experiments</a> · <a href="/control">Project Control</a></p>
    <section class="panel" id="playground" data-busy="{int(bool(lab.current))}"><h2>Compare on identical photos</h2>
    <div class="actions">{choices}</div>
    <p>Optional burger-profile-v1 uses one annotated photo for a geometric preview only. colmap-food-pre-v1 masks the background before matching.</p><p>One shared set of oriented inputs. Time includes engine startup and packaging. Lower reprojection error is better for matching. Visual realism requires a separate review.</p>
    <button class="button" id="burger" {"" if burger_ready else "disabled"}>Run burger · 6 photos</button>
    <label>Or choose 4–24 overlapping JPEGs<input type="file" id="photos" multiple accept="image/jpeg"></label>
    <button class="button button--secondary" id="compare">Compare my photos</button>
    <p id="feedback" role="status">{"Processing. Results refresh automatically." if lab.current else "Ready"}</p></section>
    <p>Phone sharing grants anyone with the link access to one model for 15 minutes on trusted Wi-Fi. Starting another share closes the first.</p>
    <details class="panel" {"open" if share else ""}><summary>Saved models · 3D and AR ({len(state.ar_models)})</summary><ul>{available}</ul></details>
    <h2>Experiment history</h2>{"".join(history)}
    <script type="module" src="/workspace-static/playground.js"></script>"""
    return html(
        views._layout("AI Playground", body, Platform.RESEARCH, active="evolution", context=context)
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
