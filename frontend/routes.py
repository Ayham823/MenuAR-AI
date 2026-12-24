"""Two local workspace surfaces and their typed read API."""

import json
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from backend.capture_pair import Pair, screen
from backend.errors import Fault
from backend.level_generation import LEVEL, MAX_BODY_BYTES, GenerationBusy
from backend.operations import OperationalSnapshot, describe_operations
from backend.schemas import Command, PathID
from backend.spatial_study import owned_study, study_image, study_snapshot
from backend.stage09_records import IntegrationView, fixture_thumbnails, projection
from backend.triposr_comparator import owned_asset, owned_receipt
from frontend import (
    comparator,
    generation,
    lab,
    models,
    playground,
    read_api,
    spatial_study,
    views,
)
from frontend.access import CONTEXT_HEADER, read
from frontend.catalog import (
    CONTROL_ALIASES,
    CONTROL_MOVED,
    RESEARCH_ALIASES,
    Platform,
    pages,
    platform_root,
)
from frontend.shell import search_index

api = APIRouter(prefix="/api/v1/workspace", tags=["Stage 07 workspace"])
ui = APIRouter(include_in_schema=False)

UI_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
}
CONTEXT_PARAMETER = {
    "parameters": [
        {
            "name": CONTEXT_HEADER,
            "in": "header",
            "required": True,
            "description": "Noncredential context from the current local workspace page.",
            "schema": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
        }
    ]
}


class Readiness(Command):
    status: Literal["ready"] = "ready"


@api.get("/{platform}/overview", response_model=read_api.Overview, openapi_extra=CONTEXT_PARAMETER)
def overview(request: Request, platform: Platform) -> read_api.Overview:
    return read(request, platform, lambda records, _binding: read_api.overview(records))


@api.get(
    "/{platform}/integration",
    response_model=IntegrationView | None,
    openapi_extra=CONTEXT_PARAMETER,
)
def integration(request: Request, platform: Platform) -> IntegrationView | None:
    def guarded(records, _binding):
        source_reader = None
        if platform is Platform.CONTROL:
            try:
                source_reader = request.app.state.local_workspace.get(Platform.RESEARCH).grant
            except Fault:
                pass
        try:
            return projection(records, source_reader)
        except Fault as error:
            if error.status in (401, 404, 409, 422):
                raise Fault(503, "fixture_workspace_unavailable") from error
            raise

    return read(request, platform, guarded)


@api.get("/research/integration/thumbnails/{session_id}", openapi_extra=CONTEXT_PARAMETER)
def capture_thumbnails(request: Request, response: Response, session_id: PathID) -> dict[int, str]:
    response.headers["Cache-Control"] = "no-store"

    def guarded(records, _binding):
        try:
            return fixture_thumbnails(records, session_id)
        except Fault as error:
            if error.status in (409, 422):
                raise Fault(503, "fixture_workspace_unavailable") from error
            raise

    return read(request, Platform.RESEARCH, guarded)


@api.get("/{platform}/context", status_code=204, openapi_extra=CONTEXT_PARAMETER)
def current_context(request: Request, platform: Platform) -> Response:
    read(request, platform, lambda _records, _binding: None)
    return Response(status_code=204)


@api.get("/control/readiness", response_model=Readiness, openapi_extra=CONTEXT_PARAMETER)
def workspace_readiness(request: Request) -> Readiness:
    read(
        request,
        Platform.CONTROL,
        lambda _records, _binding: request.app.state.service.require_ready(),
    )
    return Readiness()


@api.get("/control/operations", response_model=OperationalSnapshot, openapi_extra=CONTEXT_PARAMETER)
def workspace_operations(request: Request) -> OperationalSnapshot:
    return read(
        request,
        Platform.CONTROL,
        lambda records, _binding: describe_operations(
            request.app.state.service, request.app.state.request_events, records
        ),
    )


@api.get(
    "/{platform}/records/{kind}/{record_id}",
    response_model=read_api.RecordView,
    openapi_extra=CONTEXT_PARAMETER,
)
def record(
    request: Request, platform: Platform, kind: read_api.RecordKind, record_id: PathID
) -> read_api.RecordView:
    return read(
        request,
        platform,
        lambda records, _binding: read_api.record(records, platform, kind, record_id),
    )


def html(content: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(content, status_code=status, headers=UI_HEADERS)


def display(request: Request, platform: Platform, slug: str) -> Response:
    page = pages(platform).get(slug)
    moved = CONTROL_MOVED.get(slug) if platform is Platform.CONTROL else None
    if page is None and moved is None:
        return html(views.denied(platform, 404), 404)
    try:
        context = read(
            request, platform, lambda _records, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(platform, error.status), error.status)
    if address := moved or page.address:
        return RedirectResponse(address, status_code=307, headers=UI_HEADERS)
    state = request.app.state
    saved = getattr(state, "ar_models", [])
    trials = getattr(state, "playground", None)
    if trials and slug == "3d-ar":
        saved = [*saved, *trials.entries()]
    response = html(
        views.render_page(
            platform,
            page,
            platform_root(platform),
            context,
            getattr(state, "phone_share", None),
            saved,
            request.query_params,
            trials,
            lab.live_share(state) if trials else None,
        )
    )
    if platform is Platform.RESEARCH and slug == "studio":
        response.headers["Content-Security-Policy"] = UI_HEADERS["Content-Security-Policy"].replace(
            "img-src 'self'", "img-src 'self' blob:"
        )
    return response


@ui.get("/")
def home() -> RedirectResponse:
    return RedirectResponse("/ai", status_code=307)


@ui.get("/ai/search-index")
def research_search(request: Request) -> Response:
    return _search(request, Platform.RESEARCH)


@ui.get("/control/search-index")
def control_search(request: Request) -> Response:
    return _search(request, Platform.CONTROL)


def _search(request: Request, platform: Platform) -> Response:
    """What the search dialog can find; committed catalogs only, behind the same access check."""
    read(request, platform, lambda *_: None, require_context=False)
    return JSONResponse(search_index(), headers=UI_HEADERS)


@ui.get("/ai")
@ui.get("/ai/{slug}")
def research(request: Request, slug: str = "") -> Response:
    return display(request, Platform.RESEARCH, RESEARCH_ALIASES.get(slug, slug))


def _model(request: Request, ident: str):
    """A verified saved 3D package, or None; same access check as the pages."""
    try:
        read(
            request,
            Platform.RESEARCH,
            lambda _records, binding: binding.context,
            require_context=False,
        )
    except Fault:
        return None
    saved = models.find(getattr(request.app.state, "ar_models", []), ident)
    store = getattr(request.app.state, "generation", None)
    if not saved and ident.startswith("trial-") and getattr(request.app.state, "playground", None):
        saved = models.find(request.app.state.playground.entries(), ident)
    return saved or (store.model(ident) if store else None)


@ui.get("/ai/generate/{version}")
@ui.get("/ai/generate/{version}/{run_id}")
def generate_view(request: Request, version: str, run_id: UUID | None = None) -> Response:
    try:
        context = read(
            request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    store = getattr(request.app.state, "generation", None)
    record = store.read(run_id) if store is not None and run_id is not None else None
    if version != LEVEL or (run_id is not None and record is None):
        return html(views.denied(Platform.RESEARCH, 404), 404)
    return HTMLResponse(
        generation.page(context, store, record), headers={**UI_HEADERS, "Cache-Control": "no-store"}
    )


@ui.get("/ai/generate/{version}/{run_id}/photo/{kind}/{index}")
def generation_photo(
    request: Request, version: str, run_id: UUID, kind: Literal["original", "input"], index: int
) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None, require_context=False)
    store = getattr(request.app.state, "generation", None)
    receipt = store.read(run_id) if store and version == LEVEL else None
    if receipt is None or not 0 <= index < len(receipt["photos"]):
        raise Fault(404, "generation_photo_unavailable")
    path = store.directory(run_id) / kind / f"{index:02d}.jpg"
    try:
        photo = path.read_bytes()
    except FileNotFoundError as exc:
        raise Fault(404, "generation_photo_unavailable") from exc
    expected = receipt["photos"][index]["sha256" if kind == "original" else "input_sha256"]
    if sha256(photo).hexdigest() != expected:
        raise Fault(409, "generation_photo_digest_mismatch")
    return Response(
        photo, media_type="image/jpeg", headers={**UI_HEADERS, "Cache-Control": "no-store"}
    )


@api.post("/research/generation", openapi_extra=CONTEXT_PARAMETER)
async def start_generation(request: Request) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None)
    store = getattr(request.app.state, "generation", None)
    if store is None:
        raise Fault(503, "generation_disabled")
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise Fault(415, "generation_json_required")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise Fault(413, "generation_upload_too_large")
        body.extend(chunk)
    try:
        data = json.loads(body)
        if not isinstance(data, dict) or data.get("level") != LEVEL:
            raise ValueError("Unknown generation version.")
        read(request, Platform.RESEARCH, lambda *_: None)
        parent = data.get("parent")
        if parent is not None:
            try:
                parent = UUID(hex=parent)
            except (ValueError, AttributeError, TypeError) as exc:
                raise ValueError("Unknown earlier run.") from exc
        run_id = await run_in_threadpool(store.submit, data.get("photos"), parent)
    except GenerationBusy:
        return JSONResponse({"message": "A generation is already running."}, status_code=409)
    except (ValueError, RecursionError) as exc:
        message = str(exc) if type(exc) is ValueError else "Invalid upload payload."
        return JSONResponse({"message": message}, status_code=422)
    return JSONResponse({"url": f"/ai/generate/{LEVEL}/{run_id.hex}"}, status_code=202)


@api.get("/research/generation/{run_id}", openapi_extra=CONTEXT_PARAMETER)
def generation_status(request: Request, run_id: UUID) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None)
    store = getattr(request.app.state, "generation", None)
    receipt = store.read(run_id) if store else None
    if receipt is None:
        raise Fault(404, "generation_run_unavailable")
    return JSONResponse({"status": receipt["status"]}, headers={"Cache-Control": "no-store"})


@ui.get("/ai/models/{ident}/bread-phone")
def bread_phone(request: Request, ident: str) -> Response:
    entry = _model(request, ident)
    comparison = models.bread_comparison(getattr(request.app.state, "ar_models", []))
    if entry and comparison and entry in comparison[0]:
        raw = models.bread_phone_capture()
        if raw:
            return Response(
                raw,
                media_type="image/jpeg",
                headers={**UI_HEADERS, "Cache-Control": "private, no-store"},
            )
    return JSONResponse({"detail": "not found"}, 404, headers=UI_HEADERS)


@ui.get("/ai/models/{ident}/bread-photo/{index}")
def original_bread_photo(request: Request, ident: str, index: int) -> Response:
    entry = _model(request, ident)
    saved = getattr(request.app.state, "ar_models", [])
    comparison = models.bread_comparison(saved)
    if entry and comparison and entry in comparison[0]:
        raw = models.bread_photo(saved, index)
        if raw:
            return Response(
                raw,
                media_type="image/jpeg",
                headers={**UI_HEADERS, "Cache-Control": "private, no-store"},
            )
    return JSONResponse({"detail": "not found"}, 404, headers=UI_HEADERS)


@ui.get("/ai/models/{ident}/points")
def model_points(
    request: Request,
    ident: str,
    limit: Annotated[int, Query(ge=1, le=models.POINT_LIMIT)] = models.POINT_LIMIT,
) -> Response:
    """Saved points for the viewer; a preview asks for fewer, thinned evenly."""
    entry = _model(request, ident)
    if entry is None:
        return JSONResponse({"detail": "not found"}, 404, headers=UI_HEADERS)
    return JSONResponse(
        models.points(entry, limit), headers={**UI_HEADERS, "Cache-Control": "no-store"}
    )


@ui.get("/ai/models/{ident}/download/{kind}")
def model_download(request: Request, ident: str, kind: Literal["glb", "usdz"]) -> Response:
    entry = _model(request, ident)
    if entry is None or kind not in entry.files:
        return JSONResponse({"detail": "not found"}, 404, headers=UI_HEADERS)
    media = "model/gltf-binary" if kind == "glb" else "model/vnd.usdz+zip"
    return FileResponse(
        entry.files[kind], media_type=media, filename=entry.files[kind].name, headers=UI_HEADERS
    )


@ui.get("/ai/studio/sessions/{session_id}")
def research_session(request: Request, session_id: PathID) -> Response:
    response = display(request, Platform.RESEARCH, "studio")
    if response.status_code != 200:
        return response
    return RedirectResponse(f"/ai/studio?record={session_id}", status_code=307, headers=UI_HEADERS)


@ui.get("/ai/studio/pair-check")
def capture_pair_view(request: Request) -> HTMLResponse:
    try:
        context = read(
            request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    return html(views.capture_pair(context))


@api.post("/research/capture-pair", openapi_extra=CONTEXT_PARAMETER)
def capture_pair_screen(request: Request, response: Response, pair: Pair) -> dict:
    read(request, Platform.RESEARCH, lambda *_: None)
    result = screen(pair)
    read(request, Platform.RESEARCH, lambda *_: None)
    response.headers["Cache-Control"] = "no-store"
    return result


@ui.get("/ai/studio/comparators/{job_id}")
def comparator_view(request: Request, job_id: PathID) -> HTMLResponse:
    try:
        context, receipt = read(
            request,
            Platform.RESEARCH,
            lambda records, binding: (binding.context, owned_receipt(records, job_id)),
            require_context=False,
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    return HTMLResponse(
        comparator.render(context, receipt),
        headers={
            **UI_HEADERS,
            "Content-Security-Policy": UI_HEADERS["Content-Security-Policy"].replace(
                "img-src 'self'", "img-src 'self' blob:"
            ),
        },
    )


@api.get("/research/comparators/{job_id}/status", status_code=204, openapi_extra=CONTEXT_PARAMETER)
def comparator_status(request: Request, job_id: PathID) -> Response:
    receipt = read(
        request, Platform.RESEARCH, lambda records, _binding: owned_receipt(records, job_id)
    )
    if receipt["status"] != "succeeded":
        raise Fault(404, "comparator_asset_unavailable")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@api.get("/research/comparators/{job_id}/{asset}", openapi_extra=CONTEXT_PARAMETER)
def comparator_asset(request: Request, job_id: PathID, asset: Literal["input", "mesh"]):
    body, media = read(
        request,
        Platform.RESEARCH,
        lambda records, _binding: owned_asset(
            records,
            job_id,
            asset,
            profile_limit=request.app.state.service.settings.comparator_limit(records.scope),
        ),
    )
    return Response(body, media_type=media)


@ui.get("/ai/studio/spatial-studies/{study_id}")
def spatial_study_view(request: Request, study_id: PathID) -> HTMLResponse:
    try:
        context, receipt = read(
            request,
            Platform.RESEARCH,
            lambda records, binding: (binding.context, owned_study(records, study_id)),
            require_context=False,
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    return HTMLResponse(
        spatial_study.render(context, receipt),
        headers={
            **UI_HEADERS,
            "Cache-Control": "no-store",
            "Content-Security-Policy": UI_HEADERS["Content-Security-Policy"].replace(
                "img-src 'self'", "img-src 'self' blob:"
            ),
        },
    )


@api.get(
    "/research/spatial-studies/{study_id}/revisions/{revision}", openapi_extra=CONTEXT_PARAMETER
)
def spatial_revision(request: Request, study_id: PathID, revision: int) -> Response:
    body = read(
        request,
        Platform.RESEARCH,
        lambda records, _binding: study_snapshot(records, study_id, revision),
    )
    return Response(body, media_type="application/json", headers={"Cache-Control": "no-store"})


@api.get(
    "/research/spatial-studies/{study_id}/images/{capture_id}", openapi_extra=CONTEXT_PARAMETER
)
def spatial_source_image(request: Request, study_id: PathID, capture_id: PathID) -> Response:
    body, media = read(
        request,
        Platform.RESEARCH,
        lambda records, _binding: study_image(records, study_id, capture_id),
    )
    return Response(body, media_type=media, headers={"Cache-Control": "no-store"})


@api.get("/research/spatial-studies/{study_id}", openapi_extra=CONTEXT_PARAMETER)
def spatial_receipt(request: Request, response: Response, study_id: PathID):
    response.headers["Cache-Control"] = "no-store"
    return read(
        request, Platform.RESEARCH, lambda records, _binding: owned_study(records, study_id)
    )


@ui.get("/control")
@ui.get("/control/{slug}")
def control(request: Request, slug: str = "") -> Response:
    return display(request, Platform.CONTROL, CONTROL_ALIASES.get(slug, slug))


ui.get("/ai/playground/runs")(lab.page)
ui.get("/ai/playground/photo/{ident}/{index}")(playground.photo)
api.post("/research/playground", openapi_extra=CONTEXT_PARAMETER)(playground.command)
