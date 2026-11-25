"""Public menu pages, published dish views and server-generated QR codes."""

from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
import qrcode
from qrcode.image.pil import PilImage
from ai.level_registry import LEVEL_BY_KEY


def parse_origin(value):
    """Require an HTTP(S) origin without paths, credentials or URL modifiers."""
    if not value or len(value) > 280 or not value.isascii() or any(char.isspace() for char in value):
        raise ValueError('public origin must be a short HTTP(S) origin')
    parts = urlsplit(value)
    # urllib validates the port when the property is read.
    port = parts.port
    if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
            or parts.path not in ('', '/') or parts.query or parts.fragment
            or any(char in value for char in '\\?#%') or (port is not None and not 1 <= port <= 65535)):
        raise ValueError('public origin must be an HTTP(S) origin without a path, query or credentials')
    return f'{parts.scheme}://{parts.netloc}'


def qr_png(url):
    buffer = BytesIO()
    qrcode.make(url, image_factory=PilImage, box_size=8, border=4).save(buffer, format='PNG')
    return buffer.getvalue()


def install_menus(app, store, public_origin=None, *, preview_owner=None):
    origin = parse_origin(public_origin) if public_origin is not None else None
    page = Path(__file__).with_name('menu.html').read_text(encoding='utf-8')

    def menu(owner_id):
        record = store.public_menu(str(owner_id))
        if record is None:
            raise HTTPException(404, 'menu not found')
        return record

    def qr_origin(request):
        if origin is not None:
            return origin
        if request.url.hostname not in ('localhost', '127.0.0.1', '::1'):
            raise HTTPException(503, 'set MENUAR_PUBLIC_ORIGIN to generate a shareable QR code')
        return parse_origin(str(request.base_url))

    if preview_owner is not None:
        @app.get('/jobs/{job_id}/qr.png', response_class=Response)
        def private_result_qr(job_id: UUID, request: Request, owner: dict = Depends(preview_owner)):
            row = store.get(str(job_id))
            if not row or row['owner_id'] != owner['id'] or row['generation_level'] not in LEVEL_BY_KEY:
                raise HTTPException(404, 'job not found')
            url = f'{qr_origin(request)}/level-{row["generation_level"]}.html?run={job_id}'
            return Response(qr_png(url), media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.get('/menu/{owner_id}', response_class=HTMLResponse)
    def menu_page(owner_id: UUID):
        menu(owner_id)
        return page

    @app.get('/public/menus/{owner_id}')
    def public_menu_data(owner_id: UUID):
        return menu(owner_id)

    @app.get('/menu/{owner_id}/qr.png', response_class=Response)
    def menu_qr(owner_id: UUID, request: Request):
        menu(owner_id)
        url = f'{qr_origin(request)}/menu/{owner_id}'
        return Response(qr_png(url), media_type='image/png', headers={'Cache-Control': 'no-store'})

    def require_published_model(dish_id):
        dish = store.public_dish(str(dish_id))
        if not dish or not (store.root / dish['job_id'] / 'model.glb').is_file():
            raise HTTPException(404, 'published dish not found')

    @app.get('/view/dishes/{dish_id}', response_class=HTMLResponse)
    def dish_page(dish_id: UUID):
        require_published_model(dish_id)
        return page

    @app.get('/view/dishes/{dish_id}/qr.png', response_class=Response)
    def dish_qr(dish_id: UUID, request: Request):
        require_published_model(dish_id)
        url = f'{qr_origin(request)}/view/dishes/{dish_id}'
        return Response(qr_png(url), media_type='image/png', headers={'Cache-Control': 'no-store'})
