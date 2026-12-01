"""Browser routes and typed read API using the canonical backend service."""

from typing import Annotated, Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import Field

from backend.errors import Fault
from backend.schemas import Command, IDField, PathID
from frontend import read_api, views
from frontend.access import CONTEXT_HEADER, COOKIE, SESSION_SECONDS, authorize, read, require_origin
from frontend.catalog import (
    CUSTOMER_AR,
    CUSTOMER_MENU,
    CUSTOMER_ORDERS,
    QR_RELEASE,
    Platform,
    pages,
    platform_root,
)

api = APIRouter(prefix="/api/v1/workspace", tags=["Stage 07 workspace"])
ui = APIRouter(include_in_schema=False)

UI_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
}
CONTEXT_PARAMETER = {
    "parameters": [
        {
            "name": CONTEXT_HEADER,
            "in": "header",
            "required": True,
            "description": "Noncredential context from the authenticated page for the current cookie.",
            "schema": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
        }
    ]
}


class SignIn(Command):
    platform: Literal["research", "restaurant", "control"]
    scope: IDField
    token: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{32,128}$")]


class SignedIn(Command):
    path: str


class Readiness(Command):
    status: Literal["ready"] = "ready"


@api.post("/session", response_model=SignedIn)
def sign_in(request: Request, response: Response, body: SignIn) -> SignedIn:
    origin = require_origin(request, mutation=True)
    platform = Platform(body.platform)
    service = request.app.state.service

    def authenticate_workspace(records):
        authorize(records.principal, platform)
        return records.principal

    principal = service.read(
        body.token,
        body.scope,
        authenticate_workspace,
        private=platform is not Platform.RESTAURANT,
    )
    browser_key = request.app.state.browser_sessions.issue(
        body.token, principal, request.cookies.get(COOKIE)
    )
    response.set_cookie(
        COOKIE,
        browser_key,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=origin.startswith("https://"),
        samesite="strict",
    )
    return SignedIn(path=platform_root(platform, body.scope))


@api.delete("/session", status_code=204, openapi_extra=CONTEXT_PARAMETER)
def sign_out(request: Request) -> Response:
    origin = require_origin(request, mutation=True)
    read(request, None, lambda _records, _session: None)
    if not request.app.state.browser_sessions.discard(request.cookies.get(COOKIE)):
        raise Fault(409, "workspace_context_stale")
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE, httponly=True, secure=origin.startswith("https://"), samesite="strict"
    )
    return response


@api.get("/{platform}/overview", response_model=read_api.Overview, openapi_extra=CONTEXT_PARAMETER)
def overview(request: Request, platform: Platform) -> read_api.Overview:
    return read(request, platform, lambda records, _session: read_api.overview(records))


@api.get("/{platform}/context", status_code=204, openapi_extra=CONTEXT_PARAMETER)
def current_context(request: Request, platform: Platform) -> Response:
    read(request, platform, lambda _records, _session: None)
    return Response(status_code=204)


@api.get("/control/readiness", response_model=Readiness, openapi_extra=CONTEXT_PARAMETER)
def workspace_readiness(request: Request) -> Readiness:
    read(
        request,
        Platform.CONTROL,
        lambda _records, _session: request.app.state.service.require_ready(),
    )
    return Readiness()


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
        lambda records, _session: read_api.record(records, platform, kind, record_id),
    )


def html(content: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(content, status_code=status, headers=UI_HEADERS)


def display(
    request: Request, platform: Platform, slug: str, tenant: str | None = None
) -> HTMLResponse:
    page = pages(platform).get(slug)
    if page is None:
        return html(views.denied(platform, 404), 404)
    try:
        principal, context = read(
            request,
            platform,
            lambda records, session: (records.principal, session.context),
            tenant=tenant,
            administrator=page.administrator,
            require_context=False,
        )
    except Fault as error:
        if not page.public:
            return html(views.denied(platform, error.status), error.status)
        principal, context = None, None
    return html(
        views.render_page(
            platform, page, platform_root(platform, tenant), principal, context=context
        )
    )


@ui.get("/")
def home() -> RedirectResponse:
    return RedirectResponse("/ai", status_code=307)


@ui.get("/workspace/sign-in")
def sign_in_page(request: Request, platform: Platform | None = None) -> HTMLResponse:
    try:
        require_origin(request)
    except Fault as error:
        status = 403 if error.status == 403 else 200
        return html(views.sign_in(platform, enabled=False), status)
    return html(views.sign_in(platform, enabled=True))


@ui.get("/ai")
@ui.get("/ai/{slug}")
def research(request: Request, slug: str = "") -> HTMLResponse:
    return display(request, Platform.RESEARCH, slug)


@ui.get("/ai/studio/sessions/{session_id}")
def research_session(request: Request, session_id: PathID) -> Response:
    response = display(request, Platform.RESEARCH, "studio")
    if response.status_code != 200:
        return response
    return RedirectResponse(f"/ai/studio?record={session_id}", status_code=307, headers=UI_HEADERS)


@ui.get("/control")
@ui.get("/control/{slug}")
def control(request: Request, slug: str = "") -> HTMLResponse:
    slug = {"project": "", "evidence": "quality", "versions": "evolution", "ar": "assets"}.get(
        slug, slug
    )
    return display(request, Platform.CONTROL, slug)


@ui.get("/restaurants")
def restaurant_entry() -> RedirectResponse:
    return RedirectResponse("/workspace/sign-in?platform=restaurant", status_code=307)


@ui.get("/restaurants/{tenant}")
@ui.get("/restaurants/{tenant}/{slug}")
def restaurant(request: Request, tenant: PathID, slug: str = "") -> HTMLResponse:
    if slug == "dishes":
        slug = "menus"
    return display(request, Platform.RESTAURANT, slug, tenant)


@ui.get("/menu/{public_menu}")
def customer_menu(public_menu: PathID) -> HTMLResponse:
    return html(views.render_page(Platform.RESTAURANT, CUSTOMER_MENU, "/menu", None, customer=True))


@ui.get("/menu/{public_menu}/ar/{published_dish}")
def customer_ar(public_menu: PathID, published_dish: PathID) -> HTMLResponse:
    return html(views.render_page(Platform.RESTAURANT, CUSTOMER_AR, "/menu", None, customer=True))


@ui.get("/menu/{public_menu}/orders")
def customer_orders(public_menu: PathID) -> HTMLResponse:
    return html(
        views.render_page(Platform.RESTAURANT, CUSTOMER_ORDERS, "/menu", None, customer=True)
    )


@ui.get("/r/level/{release}")
@ui.get("/r/result/{release}")
def public_qr(release: PathID) -> HTMLResponse:
    return html(views.render_page(Platform.RESEARCH, QR_RELEASE, "/ai", None, customer=True))
