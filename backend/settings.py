"""Explicit local backend configuration with synthetic-use defaults."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    root: Path
    max_artifact_bytes: int = 1_048_576

    def __post_init__(self) -> None:
        if (
            type(self.max_artifact_bytes) is not int
            or not 1 <= self.max_artifact_bytes <= 8_388_608
        ):
            raise ValueError("invalid artifact size limit")

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            Path(os.environ.get("MENUAR_DATA_DIR", ".local/stage05")),
            int(os.environ.get("MENUAR_MAX_ARTIFACT_BYTES", "1048576")),
        )

    @property
    def database(self) -> Path:
        return self.root / "menuar.sqlite3"

    @property
    def max_request_bytes(self) -> int:
        return max(262_144, 4 * ((self.max_artifact_bytes + 2) // 3) + 4096)
