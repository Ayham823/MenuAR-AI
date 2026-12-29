"""Local product server. Run with python -m backend.product_server."""

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[1] / ".local" / "product"
API = "/product/v1"


def uid():
    return uuid4().hex


def now():
    return datetime.now(UTC).isoformat()


def check(ok, status=422):
    if not ok:
        raise HTTPException(status)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=4000)


class Branding(Input):
    theme: Literal["aubergine", "basil", "ember", "ink", "saffron"]
    monogram: str
    tagline: str
    coverImageUrl: None = None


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


def public(s):
    check(s["publishedAt"], 404)
    live = []
    for d in s["dishes"]:
        if d["published"]:
            model = next(
                (
                    m
                    for m in s["models"]
                    if m["id"] == d["approvedModelId"] and m["review"] == "approved"
                ),
                None,
            )
            live.append(
                {k: v for k, v in d.items() if k not in ("published", "approvedModelId")}
                | dict(model=model)
            )
    return dict(restaurant=s["restaurant"], categories=s["categories"], dishes=live)


def operation(s, method, path, b, query):
    r, c, d = s["restaurant"], s["categories"], s["dishes"]
    parts = path.split("/")
    key = parts[1] if len(parts) > 1 else None
    if method == "GET":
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
            d.append(item)
        return item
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
        check(type(b["approve"]) is bool and isinstance(b.get("note", ""), str))
        model.update(
            review="approved" if b["approve"] else "rejected", reviewNote=b.get("note") or None
        )
        if b["approve"]:
            item["approvedModelId"] = key
        elif item["approvedModelId"] == key:
            item["approvedModelId"] = None
        return model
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
        check(
            "@" in email
            and len(email) < 256
            and isinstance(b["password"], str)
            and 8 <= len(b["password"]) <= 256
        )
        row = db.execute("SELECT salt,secret,data FROM owners WHERE email=?", (email,)).fetchone()
        salt = row[0] if row else secrets.token_bytes(16)
        secret = hashlib.scrypt(
            b["password"].encode(), salt=salt, n=2**15, r=8, p=1, maxmem=67108864
        )
        if path.endswith("sign-up"):
            check(not row, 409)
            name = b["name"].strip()
            check(0 < len(name) <= 128)
            s = blank(name, email)
            db.execute(
                "INSERT INTO owners VALUES(?,?,?,?,NULL)", (email, salt, secret, json.dumps(s))
            )
        else:
            check(row and hmac.compare_digest(row[1], secret), 401)
            s = json.loads(row[2])
        raw = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (time.time(), token))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)", (token_hash(raw), email, time.time() + 28800)
        )
        res.set_cookie(
            "product_session",
            raw,
            httponly=True,
            secure=req.url.scheme == "https",
            samesite="strict",
            path=API,
            max_age=28800,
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
                any(
                    i["id"] == path[7:]
                    for d in public(json.loads(image[0]))["dishes"]
                    for i in d["images"]
                ),
                404,
            )
        return Response(image[1], media_type="image/jpeg")
    if method == "GET" and path.startswith("assets/"):
        name = path.split("/", 1)[1]
        check(len(name.split(".")) == 2 and name.split(".")[1] in ("glb", "usdz"), 404)
        mid, ext = name.split(".")
        owner = db.execute(
            "SELECT data FROM owners JOIN assets USING(email) WHERE assets.id=?", (mid,)
        ).fetchone()
        check(owner, 404)
        s = json.loads(owner[0])
        if not row or row[0] != owner[0]:
            check(any(x["model"] and x["model"]["id"] == mid for x in public(s)["dishes"]), 404)
        return FileResponse(
            root / "assets" / name,
            media_type="model/gltf-binary" if ext == "glb" else "model/vnd.usdz+zip",
        )
    check(row, 401)
    s = json.loads(row[0])
    from backend.product_capture import process

    result = process(db, req, s, method, path, b, root)
    if result is None:
        result = operation(s, method, path, b, req.query_params)
    if method != "GET":
        save(db, s)
    return result


def error(code):
    return JSONResponse({"error": {"code": str(code), "request_id": uid()}}, status_code=code)


def create_app(root=ROOT, *, host=None):
    root.mkdir(parents=True, exist_ok=True)
    database = root / "product.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS owners(email TEXT PRIMARY KEY,salt BLOB,secret BLOB,data TEXT,slug TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,email TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,email TEXT);
        """)
    from backend.product_capture import install

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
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
                            req.headers, chunks(), max_files=1, max_fields=2, max_part_size=4096
                        ).parse()
                        try:
                            file = form.get("image")
                            if not hasattr(file, "read"):
                                return error(422)
                            req.state.payload = {
                                "image": await file.read(),
                                "alt": form.get("alt", ""),
                            }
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
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = (
            "camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()"
            if not req.url.path.startswith(API)
            else "camera=(), microphone=(), geolocation=()"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'self'; object-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src 'self' blob:; media-src 'self' blob:"
        )
        return response

    @app.api_route(API + "/{path:path}", methods=["POST", "PUT", "PATCH", "DELETE", "GET"])
    def api(path: str, request: Request, response: Response):
        try:
            with closing(sqlite3.connect(database)) as db, db:
                if request.method != "GET":
                    db.execute("BEGIN IMMEDIATE")
                result = dispatch(
                    db, request, response, path, getattr(request.state, "payload", {}), root
                )
            if hasattr(request.state, "purge"):
                from backend.product_lifecycle import cleanup

                cleanup(database, root)
            if hasattr(request.state, "work"):
                from starlette.background import BackgroundTask

                from backend.product_capture import execute

                return JSONResponse(result, background=BackgroundTask(execute, *request.state.work))
            return result
        except HTTPException as exc:
            return error(exc.status_code)
        except sqlite3.IntegrityError:
            return error(409)
        except (ValidationError, KeyError, TypeError, AttributeError, ValueError):
            return error(422)

    @app.get("/{path:path}")
    def page(path: str):
        ui = (root / "ui").resolve()
        if path == "capture-upload.js":
            return error(404)
        target = (ui / path).resolve()
        if not target.is_relative_to(ui):
            return error(404)
        if not target.is_file():
            target = ui / "index.html"
        return FileResponse(target) if target.is_file() else error(503)

    return app


if __name__ == "__main__":
    import argparse

    import uvicorn

    from backend.product_lifecycle import recover

    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", type=str)
    args = parser.parse_args()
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
    app = create_app(host=args.phone)
    recover(ROOT)
    uvicorn.run(
        app,
        host=args.phone or "127.0.0.1",
        port=5182,
        proxy_headers=False,
        ws="websockets",
        ws_max_size=4096,
        **tls,
    )
