"""Explicit local backend configuration with synthetic-use defaults."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class Settings:
    root: Path
    max_artifact_bytes: int = 1_048_576
    workspace_origin: str | None = None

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
        return cls(
            Path(os.environ.get("MENUAR_DATA_DIR", ".local/stage05")),
            int(os.environ.get("MENUAR_MAX_ARTIFACT_BYTES", "1048576")),
            os.environ.get("MENUAR_WORKSPACE_ORIGIN"),
        )

    @property
    def database(self) -> Path:
        return self.root / "menuar.sqlite3"

    @property
    def max_request_bytes(self) -> int:
        return max(262_144, 4 * ((self.max_artifact_bytes + 2) // 3) + 4096)
