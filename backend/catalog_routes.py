"""Read-only JSON lists of engine versions and saved levels.

They hold only records that are committed to the repository, so they need no grant, like the
contract schemas. Private trials, photos and folders of this computer are never part of them.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from backend import engine_catalog
from backend.errors import Fault
from scripts import levels

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])
MAX_PAGE = 200


@router.get("/engines")
def engines():
    """Every engine version in display order."""
    rows = [engine_catalog.record(version) for version in engine_catalog.load().values()]
    return {"total": len(rows), "items": rows}


@router.get("/engines/{ident}")
def engine(ident: str):
    version = engine_catalog.load().get(ident)
    if version is None:
        raise Fault(404, "not_found")
    return engine_catalog.record(version)


@router.get("/levels")
def level_list(
    stage: Annotated[str | None, Query(pattern=levels.STAGE.pattern + "$", max_length=3)] = None,
    engine: Annotated[str | None, Query(pattern=levels.ENGINE.pattern + "$", max_length=3)] = None,
    outcome: Literal["positive", "negative", "mixed"] | None = None,
    engine_version: Annotated[str | None, Query(max_length=25)] = None,
    after: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
):
    """Saved levels in recorded order. Pass ``next`` as ``after`` to read the following page."""
    rows = [
        level
        for level in levels.load().values()
        if (stage is None or level["stage"] == stage)
        and (engine is None or engine in level["engines"])
        and (outcome is None or level["outcome"] == outcome)
        and (
            engine_version is None
            or level.get("experiment", {}).get("engine_version") == engine_version
        )
    ]
    start = 0
    if after is not None:
        start = next((i for i, level in enumerate(rows, 1) if level["id"] == after), None)
        if start is None:
            raise Fault(422, "invalid_request")
    page = rows[start : start + limit]
    keys = ("id", "title", "stage", "engines", "classification", "outcome", "commit")
    return {
        "total": len(rows),
        "items": [{key: level[key] for key in keys} for level in page],
        "next": page[-1]["id"] if start + limit < len(rows) else None,
    }


@router.get("/levels/{ident}")
def level(ident: str):
    """One level in full, with its saved metrics, limitations and experiment record."""
    found = levels.load().get(ident)
    if found is None:
        raise Fault(404, "not_found")
    return found
