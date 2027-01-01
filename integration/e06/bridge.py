"""E06 read-only sidecar for the published PoC-01 release (NBV-04 planner included). Start in its own Python process."""

import json
import os
import subprocess
import sys
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[2]
PIN = "f8c6b05410a1cb3db8f39acfeaa58057601364d3"  # PoC-01 as published on main (PR 266)
FILES = {  # SHA-256 of the Git blobs; views.py and nbv04.py are the same as in NBV-04 (efdff4b)
    "geometry/views.py": "cbd2ac2716779cd1448e47eda3eb07096fbe866f8c4153cd647e2187ffecf41d",
    "algorithms/nbv04.py": "aefc016efa1c872a5057a82f67ff4a5dad15fc452eecd724f4a8ccd5fc4213b2",
    "algorithms/poc01.py": "b8b28ad5fa8ae470c06025bcd63cd28e5337eeb4efe411beaa44e1d00cd08869",
}
GRID = (  # the set of views that the published PoC-01 run chose from
    "research/fa_monbv/results/poc01/20261230T183944_698006Z/summary.json",
    "1e7bd99533031ea5d7b8004c6e0abea9601c1d321982d61cf2a7146777cd3645",
)
METHODS = ("mad", "support", "shape")
FRAME = "object_z_up_degrees"


@lru_cache(maxsize=1)
def runtime():
    if "fa_monbv" in sys.modules:
        raise RuntimeError("Run the bridge in a separate process")
    hashes = {}
    with TemporaryDirectory(dir=ROOT / ".local") as tmp:
        base = Path(tmp) / "fa_monbv"
        base.mkdir()
        (base / "__init__.py").touch()
        for name, wanted in FILES.items():
            data = subprocess.check_output(
                ["git", "show", PIN + ":research/fa_monbv/src/fa_monbv/" + name], cwd=ROOT
            )
            hashes[name] = sha256(data).hexdigest()
            if hashes[name] != wanted:
                raise RuntimeError(f"{name} is not the published file")
            target = base / name
            target.parent.mkdir(exist_ok=True)
            (target.parent / "__init__.py").touch()
            target.write_bytes(data)
        sys.path.insert(0, tmp)
        try:
            from fa_monbv.algorithms import poc01
            from fa_monbv.algorithms.nbv04 import Planner
            from fa_monbv.geometry import views
        finally:
            sys.path.remove(tmp)
    return Planner, views, hashes, poc01


@lru_cache(maxsize=1)
def published_views():
    """The candidate views of the release itself, read from the pinned commit. None are made here."""
    data = subprocess.check_output(["git", "show", PIN + ":" + GRID[0]], cwd=ROOT)
    if sha256(data).hexdigest() != GRID[1]:
        raise RuntimeError("The published set of views is not the pinned file")
    rows = json.loads(data)["meta"]["grid_deg"]
    return [dict(id=f"g{i}", az=float(az), el=float(el)) for i, (az, el) in enumerate(rows)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Pose(Strict):
    id: str = Field(pattern="^[A-Za-z0-9_.-]{1,64}$")
    az: float = Field(ge=0, lt=360)
    el: float = Field(ge=0, le=90)


class Case(Strict):
    frame: Literal["object_z_up_degrees"]
    source: Literal["simulation", "recorded", "shadow"]
    poses: list[Pose] = Field(min_length=2, max_length=256)
    history: list[str] = Field(min_length=1, max_length=255)
    h: float | None = Field(default=None, ge=0, le=1)
    target: Literal["cheese", "bun-top"] | None = None  # chosen by a person, never detected

    @model_validator(mode="after")
    def validate_set(self):
        ids = {p.id for p in self.poses}
        seen = set(self.history)
        if len(ids) != len(self.poses) or len(seen) != len(self.history) or not seen < ids:
            raise ValueError("Need unique IDs and an unused candidate")
        return self


def compare(case):
    start = perf_counter()
    planner, _, _, poc01 = runtime()
    index = {p.id: i for i, p in enumerate(case.poses)}
    past = [index[name] for name in case.history]
    plan = planner([(p.az, p.el) for p in case.poses])
    options = {}
    for method in METHODS:
        j, scores = plan.decide(method, past, h=case.h)
        options[method] = dict(target=case.poses[j].model_dump(), score=float(scores[j]))
    j, applied = poc01.guided(plan, past, case.target)
    total, overlap, gain = poc01.explain(plan, past)
    guided = dict(
        target=case.poses[j].model_dump(),
        manualTarget=case.target,
        bandApplied=applied,
        total=float(total[j]),
        overlap=float(overlap[j]),
        gain=float(gain[j]),
    )
    digest = sha256(json.dumps(case.model_dump(), sort_keys=True).encode()).hexdigest()
    return dict(
        pin=PIN,
        inputSha256=digest,
        source=case.source,
        advisoryOnly=True,
        shapeFallback=case.h is None,
        options=options,
        guided=guided,
        elapsedMs=round(1000 * (perf_counter() - start), 3),
    )


def create_app():
    app = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    enabled = os.getenv("MENUAR_E06") == "1"
    if enabled:
        runtime()

    @app.middleware("http")
    async def local(request: Request, call_next):
        if request.headers.get("origin") or request.method == "POST" and not enabled:
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "disabled or non-local client"}, status_code=403)
        return await call_next(request)

    @app.get("/health")
    def health():
        return dict(enabled=enabled, pin=PIN, hashes=runtime()[2] if enabled else {})

    @app.get("/e06/capabilities")
    def capabilities():
        if not enabled:
            raise HTTPException(403, "disabled")
        return dict(
            provider="fa-monbv-poc01", researchVersion=PIN, strategies=METHODS,
            candidateSource="published-poc01-grid", views=published_views(),
        )  # fmt: skip

    @app.post("/e06/compare")
    def decide(case: Case):
        try:
            return compare(case)
        except ValueError as exc:
            raise HTTPException(422, "Invalid or repeated direction") from exc

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=5196, proxy_headers=False, access_log=False)
