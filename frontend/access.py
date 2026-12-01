"""Local browser sessions bound to the canonical scope and audience policy."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from ipaddress import ip_address
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import Request

from backend.access import Principal
from backend.errors import Fault
from backend.services import Records
from frontend.catalog import AUDIENCE, Platform

COOKIE = "menuar_workspace"
CONTEXT_HEADER = "X-Workspace-Context"
SESSION_SECONDS = 1800
SESSION_CAPACITY = 128


@dataclass(frozen=True, slots=True)
class BrowserSession:
    token: str = field(repr=False)
    principal: Principal
    context: str
    expires: float


class BrowserSessions:
    """Bounded process-local auth state. Domain records stay in the existing store."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._sessions: dict[str, BrowserSession] = {}

    def issue(self, token: str, principal: Principal, previous: str | None) -> str:
        identifier = secrets.token_urlsafe(32)
        with self._lock:
            now = monotonic()
            self._sessions = {
                key: session
                for key, session in self._sessions.items()
                if session.expires > now and key != previous
            }
            if len(self._sessions) >= SESSION_CAPACITY:
                raise Fault(429, "workspace_session_capacity")
            self._sessions[identifier] = BrowserSession(
                token, principal, uuid4().hex, now + SESSION_SECONDS
            )
        return identifier

    def get(self, key: str | None) -> BrowserSession:
        with self._lock:
            session = self._sessions.get(key) if key else None
            if session is not None and session.expires > monotonic():
                return session
            if key:
                self._sessions.pop(key, None)
        raise Fault(401, "authentication_required")

    def discard(self, key: str | None) -> bool:
        with self._lock:
            return key is not None and self._sessions.pop(key, None) is not None


def _loopback(host: str | None) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


def require_origin(request: Request, *, mutation: bool = False) -> str:
    origin = request.app.state.service.settings.workspace_origin
    if origin is None:
        raise Fault(503, "workspace_sign_in_disabled")
    peer = request.client.host if request.client else None
    listener = request.scope.get("server")
    if (
        not _loopback(peer)
        or not listener
        or not _loopback(listener[0])
        or any(
            name == "forwarded" or name == "x-real-ip" or name.startswith("x-forwarded-")
            for name in request.headers
        )
    ):
        raise Fault(403, "workspace_loopback_required")
    if request.headers.get("host") != origin.split("://", 1)[1] or (
        mutation and request.headers.get("origin") != origin
    ):
        raise Fault(403, "workspace_origin_rejected")
    return origin


def authorize(
    principal: Principal,
    platform: Platform,
    *,
    tenant: str | None = None,
    administrator: bool = False,
) -> None:
    if (principal.audience, principal.purpose) != AUDIENCE[platform]:
        raise Fault(403, "workspace_audience_forbidden")
    if tenant is not None and principal.scope != tenant:
        raise Fault(404, "not_found")
    if administrator and principal.role != "administrator":
        raise Fault(403, "workspace_role_forbidden")


def read[T](
    request: Request,
    platform: Platform | None,
    action: Callable[[Records, BrowserSession], T],
    *,
    tenant: str | None = None,
    administrator: bool = False,
    require_context: bool = True,
) -> T:
    require_origin(request)
    sessions = request.app.state.browser_sessions
    key = request.cookies.get(COOKIE)
    session = sessions.get(key)
    supplied_context = request.headers.getlist(CONTEXT_HEADER)
    if require_context and supplied_context != [session.context]:
        raise Fault(409, "workspace_context_stale")
    audience = platform if platform is not None else Platform(session.principal.audience)
    authenticated = False

    def guarded(records: Records) -> T:
        nonlocal authenticated
        authenticated = True
        if records.principal != session.principal:
            sessions.discard(key)
            raise Fault(409, "workspace_context_stale")
        authorize(records.principal, audience, tenant=tenant, administrator=administrator)
        return action(records, session)

    try:
        result = request.app.state.service.read(
            session.token,
            session.principal.scope,
            guarded,
            private=session.principal.audience != Platform.RESTAURANT,
        )
    except Fault as error:
        if not authenticated and error.status in (401, 403, 404):
            sessions.discard(key)
            if error.status != 401:
                raise Fault(409, "workspace_context_stale") from error
        raise
    # Rotation or expiry can occur while the canonical projection is being read.
    sessions.get(key)
    return result
