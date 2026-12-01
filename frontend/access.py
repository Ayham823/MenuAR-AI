"""Local browser sessions bound to the canonical scope and audience policy."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic

from fastapi import Request

from backend.access import Principal
from backend.errors import Fault
from backend.services import Records
from frontend.catalog import AUDIENCE, Platform

COOKIE = "menuar_workspace"
SESSION_SECONDS = 1800
SESSION_CAPACITY = 128


@dataclass(frozen=True, slots=True)
class BrowserSession:
    token: str = field(repr=False)
    scope: str
    expires: float


class BrowserSessions:
    """Bounded process-local auth state. Domain records stay in the existing store."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._sessions: dict[str, BrowserSession] = {}

    def issue(self, token: str, scope: str, previous: str | None) -> str:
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
            self._sessions[identifier] = BrowserSession(token, scope, now + SESSION_SECONDS)
        return identifier

    def get(self, key: str | None) -> BrowserSession:
        with self._lock:
            session = self._sessions.get(key) if key else None
            if session is not None and session.expires > monotonic():
                return session
            if key:
                self._sessions.pop(key, None)
        raise Fault(401, "authentication_required")

    def discard(self, key: str | None) -> None:
        if key:
            with self._lock:
                self._sessions.pop(key, None)


def require_origin(request: Request, *, mutation: bool = False) -> str:
    origin = request.app.state.service.settings.workspace_origin
    if origin is None:
        raise Fault(503, "workspace_sign_in_disabled")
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
    platform: Platform,
    action: Callable[[Records], T],
    *,
    tenant: str | None = None,
    administrator: bool = False,
) -> T:
    require_origin(request)
    session = request.app.state.browser_sessions.get(request.cookies.get(COOKIE))

    def guarded(records: Records) -> T:
        authorize(records.principal, platform, tenant=tenant, administrator=administrator)
        return action(records)

    return request.app.state.service.read(
        session.token, session.scope, guarded, private=platform is not Platform.RESTAURANT
    )
