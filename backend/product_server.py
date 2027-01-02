"""Local product server. Run with python -m backend.product_server."""

import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import product_store as store
from backend.product_engines import ENGINES, describe, verification_of

ROOT = Path(__file__).resolve().parents[1] / ".local" / "product"
API = "/product/v1"
SIGNED_IN_SECONDS = 28800
CACHE_SHORT = "private, max-age=300"
DEFECTS = Literal[
    "missing_food",
    "background_contamination",
    "incorrect_shape",
    "missing_geometry",
    "texture_distortion",
    "incorrect_scale",
    "floating_fragments",
    "excessive_holes",
    "low_visual_quality",
]


def uid():
    return uuid4().hex


def now():
    return datetime.now(UTC).isoformat()


def check(ok, status=422, reason=None):
    if not ok:
        raise HTTPException(status, reason)


def accepts(request, coding):
    """Whether the client named this content coding and did not refuse it."""
    for part in request.headers.get("accept-encoding", "").lower().split(","):
        name, _, options = part.partition(";")
        if name.strip() == coding:
            return options.replace(" ", "") not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def send_file(request, path, media, cache, coding, suffix):
    """A file, or its compressed copy beside it when there is one and the client reads it."""
    headers = {"Cache-Control": cache, "Vary": "Accept-Encoding"}
    packed = path.with_name(path.name + suffix)
    # Parts of a file are always parts of the original.
    if accepts(request, coding) and "range" not in request.headers and packed.is_file():
        return FileResponse(
            packed, media_type=media, headers=headers | {"Content-Encoding": coding}
        )
    return FileResponse(path, media_type=media, headers=headers)


class Throttle:
    """Slow down password guessing. Kept in memory because one process serves the product."""

    def __init__(self, limit=8, seconds=900):
        self.limit, self.seconds = limit, seconds
        self.failures, self.lock = {}, Lock()

    def recent(self, key):
        since = time.monotonic() - self.seconds
        return [t for t in self.failures.get(key, ()) if t > since]

    def check(self, email, address=None):
        """Many people can share one address, so it gets a higher limit than one account."""
        with self.lock:
            full = len(self.recent(email)) >= self.limit
            crowd = address is not None and len(self.recent(address)) >= 5 * self.limit
        check(not (full or crowd), 429, "too_many_attempts")

    def failed(self, *keys):
        with self.lock:
            if len(self.failures) > 5000:
                self.failures = {k: v for k in self.failures if (v := self.recent(k))}
            for key in keys:
                self.failures[key] = [*self.recent(key), time.monotonic()]

    def passed(self, key):
        with self.lock:
            self.failures.pop(key, None)


# One password check needs 32 MB, so only a few run at the same time.
HASHING = BoundedSemaphore(4)


def hashed(password, salt):
    with HASHING:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=67108864)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=4000)


class Branding(Input):
    theme: Literal["aubergine", "basil", "ember", "ink", "saffron"]
    monogram: str
    tagline: str
    coverImageUrl: str | None = Field(default=None, max_length=200)


class Restaurant(Input):
    slug: str = Field(pattern="^[a-z0-9][a-z0-9-]{0,79}$")
    name: str = Field(min_length=1)
    cuisine: str
    description: str
    address: str
    phone: str
    hours: str
    currency: Literal["USD", "EUR", "GBP", "ILS"]
    branding: Branding


class Review(Input):
    approve: bool
    note: str = ""
    defects: list[DEFECTS] = Field(default=[], max_length=9)


class Nutrition(Input):
    """Per serving, as the restaurant states it. The product never fills in a value."""

    energyKcal: float | None = Field(default=None, ge=0, le=20000, allow_inf_nan=False)
    proteinG: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)
    carbohydrateG: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)
    fatG: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)


class Dish(Input):
    categoryId: str
    name: str = Field(min_length=1)
    description: str
    priceMinor: int = Field(ge=0, le=100000000)
    ingredients: list[str]
    allergens: list[
        Literal[
            "gluten",
            "crustaceans",
            "eggs",
            "fish",
            "peanuts",
            "soy",
            "milk",
            "nuts",
            "celery",
            "mustard",
            "sesame",
            "sulphites",
            "lupin",
            "molluscs",
        ]
    ]
    allergensConfirmed: bool
    diets: list[Literal["vegetarian", "vegan", "spicy"]]
    available: bool
    nutrition: Nutrition | None = None


class DishBatch(Input):
    ids: list[str] = Field(min_length=1, max_length=store.MAX_DISHES)
    available: bool | None = None
    published: bool | None = None
    categoryId: str | None = None


def blank(name, email):
    return dict(
        account=dict(id=uid(), email=email, name=name, restaurantId=None),
        restaurant=dict(
            id=uid(),
            slug="",
            name="",
            cuisine="",
            description="",
            address="",
            phone="",
            hours="",
            currency="USD",
            onboarded=False,
            branding=dict(theme="basil", monogram="", tagline="", coverImageUrl=None),
        ),
        categories=[],
        dishes=[],
        models=[],
        jobs=[],
        sessions=[],
        publishedAt=None,
    )


def find(rows, key):
    for row in rows:
        if row["id"] == key:
            return row
    raise HTTPException(404)


def guest_model(model):
    """What a guest may know about a model. Notes and captures stay with the restaurant."""
    from backend.product_size import unknown

    hidden = ("defects", "displayFactor", "glbSha256", "verification")
    measured = model["measurement"]
    return {k: v for k, v in model.items() if k not in hidden} | dict(
        sessionId=None,
        reviewNote=None,
        verification=dict(status=verification_of(model)["status"]),
        measurement=measured if measured["status"] == "verified" else unknown(),
    )


def owner_model(model):
    return model | dict(verification=verification_of(model), defects=model.get("defects", []))


def servable(model):
    return model["review"] == "approved" and verification_of(model)["status"] == "passed"


def public(s):
    check(s["publishedAt"], 404)
    live = []
    for d in s["dishes"]:
        if d["published"]:
            model = next(
                (m for m in s["models"] if m["id"] == d["approvedModelId"] and servable(m)),
                None,
            )
            live.append(
                dict(nutrition=None)
                | {k: v for k, v in d.items() if k not in ("published", "approvedModelId")}
                | dict(model=model and guest_model(model))
            )
    return dict(restaurant=s["restaurant"], categories=s["categories"], dishes=live)


def operation(s, method, path, b, query):
    r, c, d = s["restaurant"], s["categories"], s["dishes"]
    parts = path.split("/")
    key = parts[1] if len(parts) > 1 else None
    if method == "GET":
        if path == "engines":
            return [describe(ident) for ident in ENGINES]
        if path == "restaurant":
            return r
        if path == "publication":
            return dict(
                published=bool(s["publishedAt"]),
                publishedAt=s["publishedAt"],
                path="m/" + r["slug"],
                liveDishCount=sum(x["published"] for x in d),
            )
        for resource in ("categories", "dishes", "jobs", "models", "capture-sessions"):
            if parts[0] == resource and len(parts) <= 2:
                rows = s["sessions" if resource == "capture-sessions" else resource]
                if resource == "models":
                    rows = [owner_model(m) for m in rows]
                if resource == "dishes":
                    rows = [dict(nutrition=None) | x for x in rows]
                if resource == "capture-sessions":
                    from backend.product_capture import session_view

                    rows = [session_view(x) for x in rows]
                if key:
                    return find(rows, key)
                if resource == "models" and "dishId" in query:
                    return [m for m in rows if m["dishId"] == query["dishId"]]
                return rows
    if method == "PUT" and path == "restaurant":
        values = Restaurant.model_validate(b).model_dump()
        check(values["name"].strip())
        r.update(values, onboarded=True)
        s["account"]["restaurantId"] = r["id"]
        return r
    if method == "PUT" and path == "categories/order":
        ids = b["ids"]
        check(isinstance(ids, list) and sorted(ids) == sorted(x["id"] for x in c))
        c[:] = [find(c, i) for i in ids]
        for pos, x in enumerate(c):
            x["position"] = pos
        return c
    if (method == "POST" and path == "categories") or (
        method == "PATCH" and path == f"categories/{key}"
    ):
        name = b["name"].strip()
        check(0 < len(name) <= 128)
        check(all(x["id"] == key or x["name"].casefold() != name.casefold() for x in c), 409)
        if key:
            item = find(c, key)
        else:
            item = dict(id=uid(), position=len(c))
            c.append(item)
        item["name"] = name
        return item
    if method == "DELETE" and path == f"categories/{key}":
        check(not any(x["categoryId"] == key for x in d), 409)
        c.remove(find(c, key))
        for pos, x in enumerate(c):
            x["position"] = pos
        return Response(status_code=204)
    if (method == "POST" and path == "dishes") or (method == "PATCH" and path == f"dishes/{key}"):
        item = (
            find(d, key)
            if key
            else dict(id=uid(), published=False, images=[], approvedModelId=None)
        )
        data = Dish.model_validate(
            {k: item[k] for k in Dish.model_fields if k in item} | b
        ).model_dump()
        find(c, data["categoryId"])
        check(data["name"].strip())
        item.update(data, updatedAt=now())
        if not item["priceMinor"] or not item["allergensConfirmed"]:
            item["published"] = False
        if not key:
            check(len(d) < store.MAX_DISHES, 409, "too_many_dishes")
            d.append(item)
        return item
    if method == "PATCH" and path == "dishes":
        # All dishes change or none: the caller saves only after the last one succeeded.
        change = DishBatch.model_validate(b)
        for ident in dict.fromkeys(change.ids):
            fields = change.model_dump(include={"available", "categoryId"}, exclude_none=True)
            if fields:
                operation(s, method, f"dishes/{ident}", fields, query)
            if change.published is not None:
                body = dict(published=change.published)
                operation(s, "PUT", f"dishes/{ident}/publication", body, query)
        return [dict(nutrition=None) | find(d, ident) for ident in dict.fromkeys(change.ids)]
    if method == "PUT" and path == f"dishes/{key}/publication":
        item = find(d, key)
        check(type(b["published"]) is bool)
        check(not b["published"] or (item["priceMinor"] and item["allergensConfirmed"]), 409)
        item.update(published=b["published"], updatedAt=now())
        return item
    if method == "PUT" and path == "publication":
        check(type(b["published"]) is bool)
        check(not b["published"] or (r["onboarded"] and any(x["published"] for x in d)), 409)
        s["publishedAt"] = now() if b["published"] else None
        return operation(s, "GET", path, {}, query)
    if method == "POST" and path == f"models/{key}/review":
        model = find(s["models"], key)
        item = find(d, model["dishId"])
        b = Review.model_validate(b).model_dump()
        # A person decides, but only about a model whose geometry passed the check.
        check(
            not b["approve"] or verification_of(model)["status"] == "passed",
            409,
            "geometry_not_verified",
        )
        model.update(
            review="approved" if b["approve"] else "rejected",
            reviewNote=b["note"] or None,
            defects=[] if b["approve"] else b["defects"],
        )
        if b["approve"]:
            item["approvedModelId"] = key
        elif item["approvedModelId"] == key:
            item["approvedModelId"] = None
        return owner_model(model)
    raise HTTPException(404)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def save(db, s):
    db.execute(
        "UPDATE owners SET data=?,slug=? WHERE email=?",
        (json.dumps(s), s["restaurant"]["slug"] or None, s["account"]["email"]),
    )


def dispatch(db, req, res, path, b, root):
    method = req.method
    token = token_hash(req.cookies.get("product_session", ""))
    if method == "GET" and path.startswith("public/menus/"):
        row = db.execute(
            "SELECT data FROM owners WHERE slug=?", (path.split("/", 2)[2],)
        ).fetchone()
        check(row, 404)
        return public(json.loads(row[0]))
    if method == "POST" and path in ("account/sign-in", "account/sign-up"):
        email = b["email"].strip().lower()
        throttle = req.app.state.throttle
        address = "from:" + (req.client.host if req.client else "")
        throttle.check(email, address)
        check(
            "@" in email
            and len(email) < 256
            and isinstance(b["password"], str)
            and 8 <= len(b["password"]) <= 256
        )
        row = db.execute("SELECT salt,secret,data FROM owners WHERE email=?", (email,)).fetchone()
        salt = row[0] if row else secrets.token_bytes(16)
        secret = hashed(b["password"], salt)
        if path.endswith("sign-up"):
            check(not row, 409)
            name = b["name"].strip()
            check(0 < len(name) <= 128)
            s = blank(name, email)
            db.execute(
                "INSERT INTO owners VALUES(?,?,?,?,NULL)", (email, salt, secret, json.dumps(s))
            )
        else:
            if not (row and hmac.compare_digest(row[1], secret)):
                throttle.failed(email, address)
                raise HTTPException(401)
            throttle.passed(email)
            s = json.loads(row[2])
        raw = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (time.time(), token))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (token_hash(raw), email, time.time() + SIGNED_IN_SECONDS),
        )
        res.set_cookie(
            "product_session",
            raw,
            httponly=True,
            secure=req.url.scheme == "https",
            samesite="strict",
            path=API,
            max_age=SIGNED_IN_SECONDS,
        )
        return s["account"]
    if method == "POST" and path == "account/sign-out":
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
        out = Response(status_code=204)
        out.delete_cookie("product_session", path=API)
        return out
    row = db.execute(
        "SELECT data FROM owners JOIN sessions USING(email) WHERE token=? AND expires>?",
        (token, time.time()),
    ).fetchone()
    if method == "GET" and path == "account":
        return json.loads(row[0])["account"] if row else None
    if method == "GET" and path.startswith("images/"):
        image = db.execute(
            "SELECT data,jpeg FROM owners JOIN product_images USING(email) WHERE product_images.id=?",
            (path[7:],),
        ).fetchone()
        check(image, 404)
        if not row or row[0] != image[0]:
            check(
                path[7:] in shown_images(public(json.loads(image[0]))),
                404,
            )
        from backend.product_capture import smaller

        width = req.query_params.get("w")
        check(width in (None, "400", "800"))
        jpeg = smaller(path[7:], int(width), image[1]) if width else image[1]
        return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": CACHE_SHORT})
    if method == "GET" and path.startswith("assets/"):
        name = path.split("/", 1)[1]
        check(len(name.split(".")) == 2 and name.split(".")[1] in ("glb", "usdz"), 404)
        mid, ext = name.split(".")
        mid = mid.removesuffix("-m")
        owner = db.execute(
            "SELECT data FROM owners JOIN assets USING(email) WHERE assets.id=?", (mid,)
        ).fetchone()
        check(owner, 404)
        s = json.loads(owner[0])
        if not row or row[0] != owner[0]:
            check(any(x["model"] and x["model"]["id"] == mid for x in public(s)["dishes"]), 404)
        media = "model/gltf-binary" if ext == "glb" else "model/vnd.usdz+zip"
        return send_file(req, root / "assets" / name, media, CACHE_SHORT, "gzip", ".gz")
    check(row, 401, "signed_out")
    if method == "GET" and path == "research/e06":
        # Results of the optional E06 comparison, unchanged. Only this one file, never a listing.
        check(os.environ.get("MENUAR_E06") == "1", 404)
        file = root.parent / "e06" / "dashboard.json"
        check(file.is_file() and file.stat().st_size <= 8 * 1024**2, 404, "no_data")
        return Response(file.read_bytes(), media_type="application/json")
    s = json.loads(row[0])
    if path in ("account/password", "account/sign-out-everywhere") and method == "POST":
        return protect_account(db, req, s, path, b, token)
    email, request_key = s["account"]["email"], req.headers.get("idempotency-key")
    if method == "POST" and request_key is not None:
        check(store.REQUEST_KEY.fullmatch(request_key))
        digest = store.fingerprint(method, path, b)
        known, answer = store.repeated(db, email, request_key, digest)
        if known:
            return answer
    from backend.product_capture import process

    result = process(db, req, s, method, path, b, root)
    if result is None:
        result = operation(s, method, path, b, req.query_params)
    if method != "GET":
        save(db, s)
        if method == "POST" and request_key is not None and isinstance(result, dict):
            store.remember(db, email, request_key, digest, result)
    return result


def shown_images(menu):
    """Image ids that guests of a published menu may load."""
    cover = menu["restaurant"]["branding"]["coverImageUrl"] or ""
    posters = [(d["model"] or {}).get("assets", {}).get("posterUrl") for d in menu["dishes"]]
    urls = {url.rpartition("/")[2] for url in (cover, *posters) if url}
    return urls | {i["id"] for d in menu["dishes"] for i in d["images"]}


def protect_account(db, req, s, path, b, token):
    """Change the password or end all other sign-ins. The current one stays."""
    email = s["account"]["email"]
    if path.endswith("password"):
        throttle = req.app.state.throttle
        throttle.check(email)
        salt, secret = db.execute(
            "SELECT salt,secret FROM owners WHERE email=?", (email,)
        ).fetchone()
        if not hmac.compare_digest(secret, hashed(b["current"], salt)):
            throttle.failed(email)
            raise HTTPException(409, "wrong_password")
        check(isinstance(b["password"], str) and 8 <= len(b["password"]) <= 256)
        salt = secrets.token_bytes(16)
        db.execute(
            "UPDATE owners SET salt=?,secret=? WHERE email=?",
            (salt, hashed(b["password"], salt), email),
        )
    db.execute("DELETE FROM sessions WHERE email=? AND token<>?", (email, token))
    return Response(status_code=204)


def signed_in(database, token):
    with closing(store.connect(database)) as db:
        return db.execute(
            "SELECT 1 FROM sessions WHERE token=? AND expires>?", (token, time.time())
        ).fetchone()


def prepare_upload(database, req, path, payload):
    """Check the sign-in before spending time on a photo, and decode it before any write lock."""
    from backend.product_capture import prepare_photo

    check(
        signed_in(database, token_hash(req.cookies.get("product_session", ""))), 401, "signed_out"
    )
    prepare_photo(payload, path.startswith("capture-sessions/"))


def error(code, reason=None):
    detail = {"code": str(code), "request_id": uid()}
    if reason is not None:
        detail["reason"] = reason
    return JSONResponse({"error": detail}, status_code=code)


# Tested against the whole interface by tests/product_ui/e2e/headers.spec.ts.
POLICY = (
    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self' data: blob:; "
    "media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; "
    "base-uri 'none'; form-action 'self'"
)
TYPES = {".glb": "model/gltf-binary", ".usdz": "model/vnd.usdz+zip"}


def create_app(root=ROOT, *, host=None, decision_provider=None):
    from backend.product_capture import install
    from backend.product_queue import Worker

    root.mkdir(parents=True, exist_ok=True)
    database = root / "product.sqlite"
    store.create(database)
    worker = Worker(database, root)

    @asynccontextmanager
    async def lifespan(_):
        worker.start()
        yield
        worker.stop()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.throttle = Throttle()
    app.state.worker = worker
    app.state.decision_provider = decision_provider
    install(app, database)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[host] if host else ["127.0.0.1", "localhost"]
    )

    @app.middleware("http")
    async def protect(req: Request, call_next):
        if req.method not in ("GET", "HEAD"):
            if req.headers.get("origin") != str(req.base_url).rstrip("/"):
                return error(403)
            multipart = req.headers.get("content-type", "").startswith("multipart/form-data")
            body = bytearray()
            async for chunk in req.stream():
                body.extend(chunk)
                if len(body) > (8388608 if multipart else 65536):
                    return error(413)
            try:
                if multipart:
                    from starlette.formparsers import MultiPartException, MultiPartParser

                    async def chunks():
                        yield bytes(body)

                    try:
                        form = await MultiPartParser(
                            req.headers, chunks(), max_files=1, max_fields=3, max_part_size=4096
                        ).parse()
                        try:
                            file = form.get("image")
                            if not hasattr(file, "read"):
                                return error(422)
                            req.state.payload = {
                                "image": await file.read(),
                                "alt": form.get("alt", ""),
                            }
                            if "decisionId" in form:
                                req.state.payload["decisionId"] = form["decisionId"]
                            if "pose" in form:
                                req.state.payload["pose"] = json.loads(form["pose"])
                        finally:
                            await form.close()
                    except MultiPartException:
                        return error(422)
                else:
                    req.state.payload = json.loads(body or b"{}")
            except (ValueError, RecursionError):
                return error(400)
            if not isinstance(req.state.payload, dict):
                return error(422)
        response = await call_next(req)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = (
            "camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()"
            if not req.url.path.startswith(API)
            else "camera=(), microphone=(), geolocation=()"
        )
        response.headers["Content-Security-Policy"] = POLICY
        response.headers["Referrer-Policy"] = "same-origin"
        if req.url.scheme == "https":
            response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        return response

    @app.api_route(API + "/{path:path}", methods=["POST", "PUT", "PATCH", "DELETE", "GET"])
    def api(path: str, request: Request, response: Response):
        try:
            if path == "health" and request.method == "GET":
                return health(database, worker)
            payload = getattr(request.state, "payload", {})
            if isinstance(payload.get("image"), bytes):
                prepare_upload(database, request, path, payload)
            with closing(store.connect(database)) as db, db:
                # A password check takes a moment, so it must not hold the write lock.
                if request.method != "GET" and not path.startswith("account/"):
                    db.execute("BEGIN IMMEDIATE")
                result = dispatch(db, request, response, path, payload, root)
            if hasattr(request.state, "purge"):
                from backend.product_lifecycle import cleanup

                cleanup(database, root)
            if hasattr(request.state, "work"):
                worker.wake.set()
            return result
        except HTTPException as exc:
            # Starlette fills in a phrase such as "Not Found" when no reason was given.
            return error(exc.status_code, exc.detail if exc.detail.islower() else None)
        except sqlite3.OperationalError:
            logging.getLogger(__name__).exception("Database is busy or damaged")
            return error(503)
        except sqlite3.IntegrityError:
            return error(409)
        except (ValidationError, KeyError, TypeError, AttributeError, ValueError):
            return error(422)

    @app.get("/{path:path}")
    def page(path: str, request: Request):
        ui = (root / "ui").resolve()
        if path == "capture-upload.js" or path.endswith(".br"):
            return error(404)
        target = (ui / path).resolve()
        if not target.is_relative_to(ui):
            return error(404)
        if not target.is_file():
            target = ui / "index.html"
        if not target.is_file():
            return error(503)
        name = target.relative_to(ui).as_posix()
        # Built files carry a content hash in their name, so they never change.
        cache = (
            "public, max-age=31536000, immutable"
            if name.startswith("assets/")
            else "public, max-age=3600"
            if name.startswith("demo/")
            else "no-cache"
        )
        return send_file(request, target, TYPES.get(target.suffix), cache, "br", ".br")

    return app


def health(database, worker):
    """Only whether the server can work. Details are in scripts.product_check."""
    try:
        with closing(store.connect(database)) as db:
            db.execute("SELECT 1 FROM owners LIMIT 1").fetchone()
    except sqlite3.Error:
        return error(503, "database")
    return dict(status="ok") if worker.alive() else error(503, "worker")


if __name__ == "__main__":
    import argparse

    import uvicorn

    from backend.product_lifecycle import SingleServer, recover

    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", type=str)
    # Inside a container the port mapping of compose.yaml limits access to this computer.
    parser.add_argument("--container", action="store_true")
    args = parser.parse_args()
    if args.phone and args.container:
        parser.error("Choose --phone or --container")
    tls = {}
    if args.phone:
        from ipaddress import IPv4Address

        addr = IPv4Address(args.phone)
        if not addr.is_private or addr.is_unspecified or addr.is_loopback:
            parser.error("Use the private LAN address of this PC")
        tls = dict(
            ssl_certfile=str(ROOT / "tls" / (args.phone + ".crt")),
            ssl_keyfile=str(ROOT / "tls" / (args.phone + ".key")),
        )
    ROOT.mkdir(parents=True, exist_ok=True)
    with SingleServer(ROOT):
        app = create_app(host=args.phone)
        recover(ROOT)
        uvicorn.run(
            app,
            host=args.phone or ("0.0.0.0" if args.container else "127.0.0.1"),
            port=5182,
            proxy_headers=False,
            server_header=False,
            timeout_graceful_shutdown=5,
            ws="websockets",
            ws_max_size=4096,
            **tls,
        )
