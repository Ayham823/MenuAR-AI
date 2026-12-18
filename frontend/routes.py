"""Two local workspace surfaces and their typed read API."""

import json
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from backend.capture_pair import Pair, screen
from backend.errors import Fault
from backend.level_generation import MAX_BODY_BYTES, GenerationBusy
from backend.operations import OperationalSnapshot, describe_operations
from backend.schemas import Command, PathID
from backend.spatial_study import owned_study, study_image, study_snapshot
from backend.stage09_records import IntegrationView, fixture_thumbnails, projection
from backend.triposr_comparator import owned_asset, owned_receipt
from frontend import comparator, models, read_api, results, spatial_study, versions, views
from frontend.access import CONTEXT_HEADER, read
from frontend.catalog import RESEARCH_ALIASES, Platform, pages, platform_root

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


def display(request: Request, platform: Platform, slug: str) -> HTMLResponse:
    page = pages(platform).get(slug)
    if page is None:
        return html(views.denied(platform, 404), 404)
    try:
        context = read(
            request, platform, lambda _records, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(platform, error.status), error.status)
    phone = getattr(request.app.state, "phone_share", None)
    saved = getattr(request.app.state, "ar_models", [])
    extra = ""
    if platform is Platform.RESEARCH and slug == "evolution":
        extra = results.versions_section(request.app.state)
    elif platform is Platform.RESEARCH and slug == "compare":
        pair = [versions.find_run(request.app.state, request.query_params.get(k, "")) for k in "ab"]
        if all(pair):
            return html(results.compare_runs(context, *pair))
        extra = results.run_picker(request.app.state)
    response = html(
        views.render_page(
            platform,
            page,
            platform_root(platform),
            context,
            phone,
            saved,
            request.query_params,
            extra,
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


@ui.get("/ai")
@ui.get("/ai/{slug}")
def research(request: Request, slug: str = "") -> Response:
    slug = RESEARCH_ALIASES.get(slug, slug)
    if slug == "3d-ar":
        # The 3D view, AR and QR of a result now live on its one result page.
        return RedirectResponse(
            _result_for_model(request, request.query_params.get("model", "")),
            status_code=307,
            headers=UI_HEADERS,
        )
    return display(request, Platform.RESEARCH, slug)


def _result_for_model(request: Request, ident: str) -> str:
    if ident.startswith("run-") and versions.find_run(request.app.state, ident):
        return f"/ai/results/{ident}"
    entry = models.find(getattr(request.app.state, "ar_models", []), ident)
    levels = research_levels()
    if entry is not None and entry.level in levels:
        return f"/ai/results/{entry.level}"
    return "/ai/evolution"


def research_levels() -> dict:
    from frontend.research import _levels

    return _levels() or {}


@ui.get("/ai/results/{ident}")
def result_view(request: Request, ident: str) -> Response:
    try:
        context = read(
            request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    state = request.app.state
    found = versions.find_run(state, ident)
    if found is not None:
        version, store, receipt = found
        return HTMLResponse(
            results.run_page(context, state, version, store, receipt),
            headers={**UI_HEADERS, "Cache-Control": "no-store"},
        )
    level = research_levels().get(ident)
    if level is None:
        return html(views.denied(Platform.RESEARCH, 404), 404)
    entry = models.by_level(getattr(state, "ar_models", [])).get(ident)
    return html(results.level_page(context, level, entry, getattr(state, "phone_share", None)))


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
    if saved is not None:
        return saved
    found = versions.find_run(request.app.state, ident)
    return found[1].model(ident) if found else None


@ui.get("/ai/generate/{version}")
@ui.get("/ai/generate/{version}/{run_id}")
def generate_view(request: Request, version: str, run_id: UUID | None = None) -> Response:
    try:
        context = read(
            request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    known = versions.get(version)
    store = versions.store(request.app.state, version)
    if known is None:
        return html(views.denied(Platform.RESEARCH, 404), 404)
    if run_id is not None:
        # Earlier run addresses keep working; the run's one page is its result page.
        if store is None or store.read(run_id) is None:
            return html(views.denied(Platform.RESEARCH, 404), 404)
        return RedirectResponse(
            f"/ai/results/run-{run_id.hex}", status_code=307, headers=UI_HEADERS
        )
    return HTMLResponse(
        results.version_page(context, request.app.state, known),
        headers={**UI_HEADERS, "Cache-Control": "no-store"},
    )


@ui.get("/ai/generate/{version}/{run_id}/photo/{kind}/{index}")
def generation_photo(
    request: Request,
    version: str,
    run_id: UUID,
    kind: Literal["original", "input", "mask"],
    index: int,
) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None, require_context=False)
    store = versions.store(request.app.state, version)
    receipt = store.read(run_id) if store else None
    if receipt is None or not 0 <= index < len(receipt["photos"]):
        raise Fault(404, "generation_photo_unavailable")
    if kind == "mask":
        # Drawn from the saved input and masks after checking their digests; never stored.
        try:
            view = store.mask_view(run_id, index)
        except FileNotFoundError as exc:
            raise Fault(404, "generation_photo_unavailable") from exc
        except ValueError as exc:
            raise Fault(409, "generation_photo_digest_mismatch") from exc
        if view is None:
            raise Fault(404, "generation_photo_unavailable")
        return Response(
            view, media_type="image/jpeg", headers={**UI_HEADERS, "Cache-Control": "no-store"}
        )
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


def _run_reference(value) -> UUID:
    if not isinstance(value, str):
        raise ValueError("Unknown earlier run.")
    try:
        return UUID(hex=value)
    except ValueError as exc:
        raise ValueError("Unknown earlier run.") from exc


def _photos_for(state, store, data: dict) -> tuple[list, dict | None]:
    """New photos, the same session plus added photos, or another run's photos unchanged."""
    photos = data.get("photos")
    if data.get("parent") is not None:
        parent = _run_reference(data["parent"])
        earlier = store.originals(parent)
        if not isinstance(photos, list) or not photos:
            raise ValueError("Add at least one new JPEG photo.")
        return earlier + photos, {
            "kind": "added",
            "run": parent.hex,
            "earlier_photos": len(earlier),
        }
    if data.get("source") is not None:
        source = _run_reference(data["source"])
        origin = versions.store(state, str(data.get("source_level", "")))
        if origin is None:
            raise ValueError("Unknown earlier run.")
        return origin.originals(source), {
            "kind": "same_photos",
            "run": source.hex,
            "version": data["source_level"],
        }
    return photos, None


@api.post("/research/generation", openapi_extra=CONTEXT_PARAMETER)
async def start_generation(request: Request) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None)
    if not versions.stores(request.app.state):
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
        if not isinstance(data, dict) or not isinstance(data.get("level"), str):
            raise ValueError("Unknown generation version.")
        store = versions.store(request.app.state, data["level"])
        if store is None or versions.get(data["level"]) is None:
            raise ValueError("Unknown generation version.")
        read(request, Platform.RESEARCH, lambda *_: None)
        photos, lineage = await run_in_threadpool(_photos_for, request.app.state, store, data)
        if lineage is None:
            run_id = await run_in_threadpool(store.submit, photos)
        else:
            run_id = await run_in_threadpool(store.submit, photos, lineage)
    except GenerationBusy:
        return JSONResponse({"message": "A generation is already running."}, status_code=409)
    except (ValueError, RecursionError, OSError) as exc:
        message = str(exc) if type(exc) is ValueError else "Invalid upload payload."
        return JSONResponse({"message": message}, status_code=422)
    return JSONResponse({"url": f"/ai/results/run-{run_id.hex}"}, status_code=202)


@api.get("/research/generation/{run_id}", openapi_extra=CONTEXT_PARAMETER)
def generation_status(request: Request, run_id: UUID) -> Response:
    read(request, Platform.RESEARCH, lambda *_: None)
    found = versions.find_run(request.app.state, f"run-{run_id.hex}")
    if found is None:
        raise Fault(404, "generation_run_unavailable")
    return JSONResponse({"status": found[2]["status"]}, headers={"Cache-Control": "no-store"})


@ui.get("/ai/models/{ident}/points")
def model_points(request: Request, ident: str) -> Response:
    entry = _model(request, ident)
    if entry is None:
        return JSONResponse({"detail": "not found"}, 404, headers=UI_HEADERS)
    return JSONResponse(models.points(entry), headers={**UI_HEADERS, "Cache-Control": "no-store"})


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
def control(request: Request, slug: str = "") -> HTMLResponse:
    slug = {"project": "", "evidence": "quality", "versions": "evolution", "ar": "assets"}.get(
        slug, slug
    )
    return display(request, Platform.CONTROL, slug)
