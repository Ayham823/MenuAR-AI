"""FastAPI application factory, bounded JSON intake and public error envelope."""

import json
import logging
import math
import sqlite3
from asyncio import timeout
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

from backend.catalog_routes import router as catalog_router
from backend.database import migrate
from backend.errors import Fault
from backend.level_generation import MAX_BODY_BYTES, Generation
from backend.observability import install as install_observability
from backend.operations import RequestEvents
from backend.routes import router
from backend.schemas import ErrorResponse
from backend.security import HEADERS as SECURITY_HEADERS
from backend.services import Service
from backend.settings import Settings
from backend.storage import ArtifactStore
from backend.wire import MAX_INTEGER
from frontend.access import LocalWorkspace, read
from frontend.catalog import Platform
from frontend.observability import api as observability_api
from frontend.routes import api as workspace_api
from frontend.routes import ui as workspace_ui

logger = logging.getLogger("menuar.backend")


def error_response(status: int, code: str, request_id: str) -> JSONResponse:
    headers = {
        **{name.decode(): value.decode() for name, value in SECURITY_HEADERS.items()},
        "Cache-Control": "no-store",
        "X-Request-ID": request_id,
    }
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {"error": {"code": code, "request_id": request_id}}, status_code=status, headers=headers
    )


def _unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON field")
        result[name] = value
    return result


def _finite_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("nonfinite JSON value")
    return parsed


def _bounded_integer(value):
    parsed = int(value)
    if not -MAX_INTEGER <= parsed <= MAX_INTEGER:
        raise ValueError("JSON integer outside supported range")
    return parsed


class RequestBoundary:
    def __init__(
        self,
        app,
        limit: int,
        body_timeout_s: float,
        events: RequestEvents,
        enable_generation: bool = False,
    ) -> None:
        self.app = app
        self.limit = limit
        self.body_timeout_s = body_timeout_s
        self.events = events
        self.enable_generation = enable_generation

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        started = monotonic()

        async def response(response_message):
            if response_message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in response_message.get("headers", [])
                    if k.lower()
                    not in (b"x-request-id", b"cache-control", b"x-content-type-options")
                ]
                headers.extend(
                    (
                        (b"x-request-id", request_id.encode("ascii")),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                    )
                )
                response_message = {**response_message, "headers": headers}
                self.events.record(
                    state.get("operation_owner"),
                    request_id,
                    response_message["status"],
                    (monotonic() - started) * 1000,
                )
            await send(response_message)

        if scope["method"] not in ("POST", "PATCH", "PUT", "DELETE"):
            await self.app(scope, receive, response)
            return
        request = Request(scope, receive)
        content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if content_type != "application/json":
            await error_response(415, "json_required", request_id)(scope, receive, response)
            return
        data = bytearray()
        try:
            limit = self.limit
            if (
                self.enable_generation
                and scope["method"] == "POST"
                and scope["path"]
                in {
                    "/api/v1/workspace/research/generation",
                    "/api/v1/workspace/research/playground",
                }
            ):
                read(request, Platform.RESEARCH, lambda *_: None)
                limit = MAX_BODY_BYTES
            async with timeout(self.body_timeout_s):
                async for chunk in request.stream():
                    if len(chunk) + len(data) > limit:
                        raise Fault(413, "request_too_large")
                    data.extend(chunk)
            body = bytes(data)
            parsed = json.loads(
                body.decode("utf-8"),
                object_pairs_hook=_unique_fields,
                parse_constant=_finite_float,
                parse_float=_finite_float,
                parse_int=_bounded_integer,
            )
            json.dumps(parsed, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except TimeoutError:
            await error_response(408, "request_timeout", request_id)(scope, receive, response)
            return
        except Fault as error:
            await error_response(error.status, error.code, request_id)(scope, receive, response)
            return
        except ClientDisconnect:
            self.events.record(None, request_id, 400, (monotonic() - started) * 1000)
            return
        except (ValueError, UnicodeError, RecursionError):
            await error_response(422, "invalid_json", request_id)(scope, receive, response)
            return
        first = True

        async def replay():
            nonlocal first
            if first:
                first = False
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, response)


def prepare(settings: Settings) -> ArtifactStore:
    store = ArtifactStore(settings.root, settings.max_artifact_bytes)
    store.prepare()
    migrate(settings.database)
    return store


def create_app(settings: Settings | None = None, *, enable_generation: bool = False) -> FastAPI:
    settings = settings if settings is not None else Settings.from_environment()
    events = RequestEvents()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = prepare(settings)
        app.state.service = Service(settings, store)
        app.state.local_workspace = LocalWorkspace(app.state.service)
        app.state.request_events = events
        if enable_generation:
            from backend.playground import Playground

            app.state.generation = Generation(settings.root)
            app.state.playground = Playground(app.state.generation)
        try:
            yield
        finally:
            if getattr(app.state, "trial_server", None):
                from frontend.playground import stop

                stop(app.state)

    app = FastAPI(
        title="MenuAR AI development API",
        version="1.0",
        description="Scoped synthetic development API. Requests and artifact responses carry request IDs.",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        responses={
            code: {"model": ErrorResponse, "description": description}
            for code, description in {
                401: "Authentication required",
                403: "Forbidden",
                404: "Unknown or foreign resource",
                408: "Request body timeout",
                409: "State conflict or unavailable artifact",
                413: "Request too large",
                415: "JSON required",
                422: "Invalid request or contract",
                500: "Internal error",
                503: "Service not ready",
                507: "Committed artifact budget exceeded",
            }.items()
        },
    )
    app.add_middleware(
        RequestBoundary,
        limit=settings.max_request_bytes,
        body_timeout_s=settings.request_body_timeout_s,
        events=events,
        enable_generation=enable_generation,
    )

    @app.exception_handler(Fault)
    def fault(request: Request, error: Fault):
        return error_response(error.status, error.code, request.state.request_id)

    @app.exception_handler(RequestValidationError)
    def invalid(request: Request, error: RequestValidationError):
        return error_response(422, "invalid_request", request.state.request_id)

    @app.exception_handler(sqlite3.IntegrityError)
    def conflict(request: Request, error: sqlite3.IntegrityError):
        return error_response(409, "constraint_conflict", request.state.request_id)

    @app.exception_handler(sqlite3.OperationalError)
    def database_error(request: Request, error: sqlite3.OperationalError):
        if getattr(error, "sqlite_errorcode", 0) & 0xFF in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            return error_response(503, "database_busy", request.state.request_id)
        return unexpected(request, error)

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException):
        return error_response(error.status_code, "http_error", request.state.request_id)

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception):
        logger.error(
            "request_failed",
            extra={"request_id": request.state.request_id, "exception_type": type(error).__name__},
        )
        return error_response(500, "internal_error", request.state.request_id)

    @app.get("/health/live", tags=["health"])
    def live():
        return {"status": "live"}

    @app.get("/health/ready", tags=["health"])
    def ready(request: Request):
        request.app.state.service.require_ready()
        return {"status": "ready"}

    app.include_router(router)
    app.include_router(catalog_router)
    app.include_router(workspace_api)
    app.include_router(observability_api)
    app.include_router(workspace_ui)
    app.mount(
        "/workspace-static",
        StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend" / "static"),
        name="workspace-static",
    )
    install_observability(app, settings)
    return app
