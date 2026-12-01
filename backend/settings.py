"""Explicit local backend configuration with synthetic-use defaults."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from backend.access import ID, TOKEN


@dataclass(frozen=True, slots=True)
class WorkspaceGrant:
    scope: str
    token: str = field(repr=False)

    def __post_init__(self) -> None:
        if not ID.fullmatch(self.scope) or not TOKEN.fullmatch(self.token):
            raise ValueError("invalid server workspace grant configuration")


@dataclass(frozen=True, slots=True)
class Settings:
    root: Path
    max_artifact_bytes: int = 1_048_576
    workspace_origin: str | None = None
    workspace_research: WorkspaceGrant | None = None
    workspace_control: WorkspaceGrant | None = None

    def __post_init__(self) -> None:
        if (
            type(self.max_artifact_bytes) is not int
            or not 1 <= self.max_artifact_bytes <= 8_388_608
        ):
            raise ValueError("invalid artifact size limit")
        if self.workspace_origin is not None:
            origin = urlsplit(self.workspace_origin)
            if (
                origin.scheme not in ("http", "https")
                or origin.hostname not in ("127.0.0.1", "localhost")
                or origin.username is not None
                or origin.port == 0
                or self.workspace_origin != f"{origin.scheme}://{origin.netloc}"
            ):
                raise ValueError("workspace origin must be an exact local HTTP origin")

    @classmethod
    def from_environment(cls) -> "Settings":
        def workspace_grant(name: str) -> WorkspaceGrant | None:
            scope = os.environ.get(f"MENUAR_WORKSPACE_{name}_SCOPE")
            token = os.environ.get(f"MENUAR_WORKSPACE_{name}_TOKEN")
            if scope is None or token is None:
                return None
            return WorkspaceGrant(scope, token)

        return cls(
            Path(os.environ.get("MENUAR_DATA_DIR", ".local/stage05")),
            int(os.environ.get("MENUAR_MAX_ARTIFACT_BYTES", "1048576")),
            os.environ.get("MENUAR_WORKSPACE_ORIGIN"),
            workspace_grant("RESEARCH"),
            workspace_grant("CONTROL"),
        )

    @property
    def database(self) -> Path:
        return self.root / "menuar.sqlite3"

    @property
    def max_request_bytes(self) -> int:
        return max(262_144, 4 * ((self.max_artifact_bytes + 2) // 3) + 4096)
