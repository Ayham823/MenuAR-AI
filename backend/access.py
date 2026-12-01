"""Scope-bound credentials and deny-by-default endpoint policy."""

import re
import sqlite3
from dataclasses import dataclass
from hashlib import sha256

from backend.errors import Fault

TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
ID = re.compile(r"[a-f0-9]{32}")
PURPOSES = {
    "research": ("development",),
    "restaurant": ("restaurant",),
    "control": ("administration", "locked_test"),
}


@dataclass(frozen=True, slots=True)
class Principal:
    identity: str
    scope: str
    audience: str
    purpose: str
    role: str

    def permit(self, *, write: bool = False, private: bool = False) -> None:
        if self.purpose not in PURPOSES.get(self.audience, ()):
            raise Fault(403, "forbidden")
        if (self.purpose == "locked_test") != (self.role == "custodian"):
            raise Fault(403, "forbidden")
        if self.role == "administrator" and self.audience != "control":
            raise Fault(403, "forbidden")
        if self.role not in ("reader", "operator", "administrator", "custodian"):
            raise Fault(403, "forbidden")
        if private and self.audience == "restaurant":
            raise Fault(403, "forbidden")
        if write and self.role == "reader":
            raise Fault(403, "forbidden")

    def own(self, owner: str) -> None:
        if self.identity != owner and self.role not in ("administrator", "custodian"):
            raise Fault(404, "not_found")


def authenticate(connection: sqlite3.Connection, token: str, scope: str) -> Principal:
    if TOKEN.fullmatch(token) is None:
        raise Fault(401, "authentication_required")
    grant = connection.execute(
        """SELECT i.id, s.id, s.audience, s.purpose, g.role
           FROM grants g JOIN identities i ON i.id = g.identity_id
           JOIN scopes s ON s.id = g.scope_id
           WHERE g.token_sha256 = ? AND g.active = 1 AND i.active = 1""",
        (sha256(token.encode("ascii")).hexdigest(),),
    ).fetchone()
    if grant is None:
        raise Fault(401, "authentication_required")
    principal = Principal(*grant)
    if principal.scope != scope:
        raise Fault(404, "not_found")
    principal.permit()
    return principal


def provision(connection: sqlite3.Connection, principal: Principal, token: str) -> None:
    """Local operator operation. A grant never changes an existing scope's audience or purpose."""
    if (
        not ID.fullmatch(principal.identity)
        or not ID.fullmatch(principal.scope)
        or not TOKEN.fullmatch(token)
    ):
        raise ValueError("invalid scope, identity or token format")
    principal.permit()
    connection.execute("INSERT OR IGNORE INTO identities(id) VALUES (?)", (principal.identity,))
    connection.execute(
        "INSERT OR IGNORE INTO scopes VALUES (?, ?, ?)",
        (principal.scope, principal.audience, principal.purpose),
    )
    scope = connection.execute(
        "SELECT audience, purpose FROM scopes WHERE id = ?", (principal.scope,)
    ).fetchone()
    if tuple(scope) != (principal.audience, principal.purpose):
        raise ValueError("existing scope has a different audience or purpose")
    connection.execute(
        "INSERT INTO grants(token_sha256, identity_id, scope_id, role) VALUES (?, ?, ?, ?)",
        (
            sha256(token.encode("ascii")).hexdigest(),
            principal.identity,
            principal.scope,
            principal.role,
        ),
    )
