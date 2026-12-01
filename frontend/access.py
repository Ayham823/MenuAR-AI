"""Direct loopback workspace access through a fixed canonical grant per platform."""

from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import ip_address
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Request

from backend.access import Principal
from backend.errors import Fault
from backend.operations import note_control_owner
from backend.services import Records, Service
from backend.settings import WorkspaceGrant
from frontend.catalog import AUDIENCE, Platform

CONTEXT_HEADER = "X-Workspace-Context"


@dataclass(frozen=True, slots=True)
class Binding:
    grant: WorkspaceGrant
    principal: Principal
    context: str


def _principal(records: Records, platform: Platform) -> Principal:
    principal = records.principal
    if (principal.audience, principal.purpose) != AUDIENCE[platform] or principal.role != "reader":
        raise Fault(403, "workspace_grant_forbidden")
    return principal


class LocalWorkspace:
    """Pins the configured principals and invalidates drifted bindings until restart."""

    def __init__(self, service: Service):
        self._lock = Lock()
        self._bindings: dict[Platform, Binding] = {}
        settings = service.settings
        research, control = settings.workspace_research, settings.workspace_control
        if (
            settings.workspace_origin is None
            or research is None
            or control is None
            or research.scope == control.scope
        ):
            return
        bindings = {}
        for platform, grant in ((Platform.RESEARCH, research), (Platform.CONTROL, control)):
            try:
                principal = service.read(
                    grant.token,
                    grant.scope,
                    lambda records: _principal(records, platform),
                    private=True,
                )
            except Fault:
                return
            bindings[platform] = Binding(grant, principal, uuid4().hex)
        self._bindings = bindings

    def get(self, platform: Platform) -> Binding:
        with self._lock:
            binding = self._bindings.get(platform)
        if binding is None:
            raise Fault(503, "workspace_access_unavailable")
        return binding

    def invalidate(self, platform: Platform) -> None:
        with self._lock:
            self._bindings.pop(platform, None)


def _loopback(host: str | None) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


def require_origin(request: Request) -> None:
    origin = request.app.state.service.settings.workspace_origin
    if origin is None:
        raise Fault(503, "workspace_access_unavailable")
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
    target = urlsplit(origin)
    origins = request.headers.getlist("origin")
    fetch_sites = request.headers.getlist("sec-fetch-site")
    target_port = target.port or (443 if target.scheme == "https" else 80)
    if (
        request.headers.getlist("host") != [target.netloc]
        or request.scope["scheme"] != target.scheme
        or listener[1] != target_port
        or (origins and origins != [origin])
        or (fetch_sites and fetch_sites not in (["same-origin"], ["none"]))
    ):
        raise Fault(403, "workspace_origin_rejected")


def read[T](
    request: Request,
    platform: Platform,
    action: Callable[[Records, Binding], T],
    *,
    require_context: bool = True,
) -> T:
    require_origin(request)
    workspace: LocalWorkspace = request.app.state.local_workspace
    binding = workspace.get(platform)
    if require_context and request.headers.getlist(CONTEXT_HEADER) != [binding.context]:
        raise Fault(409, "workspace_context_stale")

    authenticated = False

    def guarded(records: Records) -> T:
        nonlocal authenticated
        if records.principal != binding.principal:
            raise Fault(409, "workspace_context_stale")
        authenticated = True
        note_control_owner(request, records.principal)
        return action(records, binding)

    try:
        result = request.app.state.service.read(
            binding.grant.token, binding.grant.scope, guarded, private=True
        )
    except Fault as error:
        if not authenticated:
            workspace.invalidate(platform)
            raise Fault(409, "workspace_context_stale") from error
        raise
    workspace.get(platform)
    return result
