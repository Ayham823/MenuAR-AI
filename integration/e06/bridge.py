"""E06 read-only NBV-04 sidecar. Start in its own Python process."""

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
PIN = "efdff4b08433233aa51470ecdad79e5731876f2d"
FILES = ("geometry/views.py", "algorithms/nbv04.py")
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
        for name in FILES:
            data = subprocess.check_output(
                ["git", "show", PIN + ":research/fa_monbv/src/fa_monbv/" + name], cwd=ROOT
            )
            hashes[name] = sha256(data).hexdigest()
            target = base / name
            target.parent.mkdir()
            (target.parent / "__init__.py").touch()
            target.write_bytes(data)
        sys.path.insert(0, tmp)
        try:
            from fa_monbv.algorithms.nbv04 import Planner
            from fa_monbv.geometry import views
        finally:
            sys.path.remove(tmp)
    return Planner, views, hashes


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

    @model_validator(mode="after")
    def validate_set(self):
        ids = {p.id for p in self.poses}
        seen = set(self.history)
        if len(ids) != len(self.poses) or len(seen) != len(self.history) or not seen < ids:
            raise ValueError("Need unique IDs and an unused candidate")
        return self


def compare(case):
    start = perf_counter()
    planner, _, _ = runtime()
    index = {p.id: i for i, p in enumerate(case.poses)}
    past = [index[name] for name in case.history]
    plan = planner([(p.az, p.el) for p in case.poses])
    options = {}
    for method in METHODS:
        j, scores = plan.decide(method, past, h=case.h)
        options[method] = dict(target=case.poses[j].model_dump(), score=float(scores[j]))
    digest = sha256(json.dumps(case.model_dump(), sort_keys=True).encode()).hexdigest()
    return dict(
        pin=PIN,
        inputSha256=digest,
        source=case.source,
        advisoryOnly=True,
        shapeFallback=case.h is None,
        options=options,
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
