"""How the pages show the engine versions of ``configs/engines``. Nothing about a version lives here."""

from backend import playground
from backend.engine_catalog import REVIEWED_PROFILE, SPARSE, SURFACE, EngineVersion

OUTPUTS = {SPARSE: "Sparse points", SURFACE: "Textured surface"}


def catalogue() -> list[EngineVersion]:
    """Every runnable version in the order of the registry."""
    return list(playground.ENGINES.values())


def find(ident: str | None) -> EngineVersion | None:
    return playground.ENGINES.get(ident)


def title(ident: str) -> str:
    known = find(ident)
    return known.title if known else ident


def output(version: EngineVersion) -> str:
    return OUTPUTS.get(version.result, version.result)


def outlined(ident: str | None) -> bool:
    """Whether a version shapes its model from reviewed landmarks instead of matched photos."""
    known = find(ident)
    return bool(known and known.prepare == REVIEWED_PROFILE)
