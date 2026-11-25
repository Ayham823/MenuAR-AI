"""Local development API for uploads, durable job status and generated artifacts."""
import io
import json
import os
from pathlib import Path
import re
import shutil
from typing import Literal
from uuid import UUID, uuid4
import warnings

from fastapi import FastAPI, HTTPException, Request, UploadFile, Depends
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from ai.plate_outline import pixel_polygon

from backend.app.dish_store import DishStore as Store
from backend.app.auth import COOKIE, PREVIEW_COOKIE, install_auth, set_owner_session
from backend.app.dishes import install_dishes
from backend.app.menus import install_menus

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000


def create_app(data_dir: Path | None = None, *, public_origin: str | None = None,
               showcase_dir: Path | None = None, local_preview: bool | None = None):
    data_root = data_dir or Path(os.environ.get('MENUAR_DEMO_DIR', '.local/menuar-demo'))
    if showcase_dir is None and os.environ.get('MENUAR_SHOWCASE_DIR'):
        showcase_dir = Path(os.environ['MENUAR_SHOWCASE_DIR'])
    if local_preview is None:
        local_preview = os.environ.get('MENUAR_LOCAL_PREVIEW') == '1'
    if local_preview and showcase_dir is None:
        raise ValueError('local preview sessions require a built showcase')
    if showcase_dir is not None:
        showcase_dir = showcase_dir.resolve()
        if data_root.resolve().is_relative_to(showcase_dir) or showcase_dir.is_relative_to(data_root.resolve()):
            raise ValueError('keep the gallery and private app data in separate directories')
        if not (showcase_dir / 'index.html').is_file():
            raise ValueError('MENUAR_SHOWCASE_DIR must contain a built showcase')
    store = Store(data_root)
    app = FastAPI(title='MenuAR local prototype', version='0.1')
    app.state.store = store
    session_cookie = PREVIEW_COOKIE if local_preview else COOKIE
    require_owner = install_auth(app, store, cookie_name=session_cookie)
    preview_owner_id = store.local_preview_owner_id() if local_preview else None

    if local_preview:
        @app.middleware('http')
        async def restrict_preview_to_loopback(request: Request, call_next):
            if (request.client is None or request.client.host != '127.0.0.1'
                    or request.url.hostname != '127.0.0.1'):
                return JSONResponse({'detail': 'this preview is available only on the local computer'},
                                    status_code=403)
            return await call_next(request)

    def job(job_id: UUID, owner):
        row = store.get(str(job_id))
        if row is None or row['owner_id'] != owner['id']:
            raise HTTPException(404, 'job not found')
        row['model_url'] = f'/jobs/{job_id}/model' if row['status'] == 'succeeded' else None
        return row

    @app.get('/upload' if showcase_dir is not None else '/', response_class=HTMLResponse)
    def home(request: Request):
        return upload_page(request, 'triposr')

    def upload_page(request: Request, level):
        page = Path(__file__).with_name('demo.html').read_text(encoding='utf-8')
        if os.environ.get('MENUAR_U2NETP_WEIGHTS'):
            page = page.replace('<!-- segmentation-option -->', '<option value="segmentation">Level 3 — Food Segmentation</option>')
        if preview_owner_id is None:
            return HTMLResponse(page)
        response = HTMLResponse(page.replace(
            '<html lang="ar"', f'<html data-local-preview data-generation-level="{level}" lang="ar"', 1,
        ))
        return local_session(request, response)

    def local_session(request, response):
        if request.headers.get('sec-fetch-site') == 'cross-site':
            raise HTTPException(403, 'open the preview from its local home page')
        owner = store.owner_for_session(request.cookies.get(session_cookie))
        if owner is None or owner['id'] != preview_owner_id:
            set_owner_session(store, preview_owner_id, request, response, cookie_name=session_cookie)
        return response

    if local_preview:
        @app.get('/ai/{level}', response_class=HTMLResponse)
        def level_page(level: Literal['triposr', 'preprocessing', 'segmentation'], request: Request):
            if level == 'segmentation' and not os.environ.get('MENUAR_U2NETP_WEIGHTS'):
                raise HTTPException(503, 'Segmentation checkpoint unavailable')
            return upload_page(request, level)

        @app.get('/my-generations.html', include_in_schema=False)
        @app.get('/compare.html', include_in_schema=False)
        def preview_results(request: Request):
            page = showcase_dir / request.url.path.rsplit('/', 1)[-1]
            if not page.is_file():
                raise HTTPException(404)
            return local_session(request, FileResponse(page, media_type='text/html'))

    @app.get('/health')
    def health():
        return {'status': 'ok', 'mode': 'local'}

    async def save_upload(file: UploadFile, owner: dict, dish_id=None, *, plate_diameter_cm=None,
                          generation_level='triposr', plate_outline=None):
        try:
            if generation_level == 'segmentation' and not os.environ.get('MENUAR_U2NETP_WEIGHTS'):
                raise HTTPException(503, 'Segmentation checkpoint unavailable')
            raw = await file.read(MAX_UPLOAD_BYTES+1)
            if not raw or len(raw) > MAX_UPLOAD_BYTES:
                raise HTTPException(413, 'image must be between 1 byte and 5 MiB')
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error', Image.DecompressionBombWarning)
                    with Image.open(io.BytesIO(raw)) as source:
                        if source.format not in ('PNG', 'JPEG'):
                            raise ValueError('only PNG or JPEG images are accepted')
                        expected = 'image/png' if source.format == 'PNG' else 'image/jpeg'
                        if file.content_type != expected:
                            raise ValueError('MIME type does not match decoded image')
                        if source.width * source.height > MAX_PIXELS:
                            raise ValueError('image dimensions exceed limit')
                        source.load()
                        canonical = ImageOps.exif_transpose(source).convert('RGB')
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
                raise HTTPException(415, 'invalid or unsupported image')
            if plate_outline is not None:
                if generation_level != 'segmentation':
                    raise HTTPException(422, 'A plate outline requires Level 3')
                try:
                    outline = json.loads(plate_outline)
                    pixel_polygon(outline, canonical.size)
                except (ValueError, RecursionError) as exc:
                    raise HTTPException(422, 'Invalid plate outline') from exc
            job_id = uuid4()
            folder = store.root / str(job_id)
            folder.mkdir()
            try:
                original_name = 'original.png' if expected == 'image/png' else 'original.jpg'
                (folder / original_name).write_bytes(raw)
                canonical.save(folder/'input.png', format='PNG')
                if plate_outline is not None:
                    (folder / 'plate-outline.json').write_text(json.dumps(outline))
                store.create(str(job_id), owner['id'], dish_id, plate_diameter_cm=plate_diameter_cm,
                             generation_level=generation_level)
            except (LookupError, ValueError) as exc:
                shutil.rmtree(folder)
                raise HTTPException(404 if isinstance(exc, LookupError) else 409, str(exc))
            except Exception:
                shutil.rmtree(folder)
                raise
            return job(job_id, owner)
        finally:
            await file.close()

    @app.post('/jobs', status_code=202)
    async def upload(file: UploadFile, owner: dict = Depends(require_owner)):
        return await save_upload(file, owner)

    @app.get('/jobs')
    def history(owner: dict = Depends(require_owner)):
        rows = store.list_jobs(owner['id'])
        for row in rows:
            job_id = row['id']
            folder = store.root / job_id
            row['segmentation_pilots'] = [
                variant for variant in ('segmentation-pilot', 'segmentation-u2netp', 'segmentation-reviewed-plate')
                if (folder / variant / 'comparison.json').is_file()
            ]
            row['has_segmentation_pilot'] = 'segmentation-pilot' in row['segmentation_pilots']
            row['has_original'] = any((folder / name).is_file() for name in ('original.png', 'original.jpg'))
            row['reviewed_plate'] = (folder / 'plate-outline.json').is_file()
            row['has_image'] = row['has_original'] or (folder / 'input.png').is_file()
            row['has_preprocessed'] = (folder / 'preprocessed.png').is_file()
            row['has_mesh_density'] = (folder / 'mesh-density' / 'comparison.json').is_file()
            row['has_model'] = row['status'] == 'succeeded' and (folder / 'model.glb').is_file()
            row['has_ar'] = row['has_model'] and (folder / 'model.usdz').is_file()
            if row['name'] and re.fullmatch(r'[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}', row['name'], re.I):
                row['name'] = 'Dish upload'
            review_id = row.pop('review_dish_id')
            row['review_url'] = f'/upload?dish={review_id}' if review_id and local_preview else None
        return rows

    @app.api_route('/jobs/{job_id}/mesh-density/{asset}', methods=['GET', 'HEAD'])
    def mesh_density(job_id: UUID, asset: Literal['model.glb', 'model.usdz', 'views.png', 'comparison.json'],
                     owner: dict = Depends(require_owner)):
        job(job_id, owner)
        path = store.root / str(job_id) / 'mesh-density' / asset
        if not path.is_file():
            raise HTTPException(404, 'Mesh density comparison unavailable')
        media = {'.glb': 'model/gltf-binary', '.usdz': 'model/vnd.usdz+zip'}
        return FileResponse(path, media_type=media.get(path.suffix))

    @app.api_route('/jobs/{job_id}/{variant}/{asset}', methods=['GET', 'HEAD'])
    def segmentation_pilot(job_id: UUID, variant: Literal['segmentation-pilot', 'segmentation-u2netp',
                           'segmentation-reviewed-plate'], asset: Literal['mask.png', 'mask-review.jpg', 'comparison.json',
                           'level-2.glb', 'level-3.glb', 'level-2.usdz', 'level-3.usdz'],
                           owner: dict = Depends(require_owner)):
        job(job_id, owner)
        path = store.root / str(job_id) / variant / asset
        if not path.is_file():
            raise HTTPException(404, 'pilot artifact unavailable')
        media = {'.glb': 'model/gltf-binary', '.usdz': 'model/vnd.usdz+zip'}
        return FileResponse(path, media_type=media.get(path.suffix))

    @app.get('/jobs/{job_id}/image')
    def job_image(job_id: UUID, owner: dict = Depends(require_owner)):
        job(job_id, owner)
        folder = store.root / str(job_id)
        for filename, mime in (('original.png', 'image/png'), ('original.jpg', 'image/jpeg'), ('input.png', 'image/png')):
            if (folder / filename).is_file():
                return FileResponse(folder / filename, media_type=mime)
        raise HTTPException(404, 'job image missing')

    @app.api_route('/jobs/{job_id}/ar', methods=['GET', 'HEAD'])
    def job_ar(job_id: UUID, owner: dict = Depends(require_owner)):
        if job(job_id, owner)['status'] != 'succeeded':
            raise HTTPException(409, 'model is not ready')
        path = store.root / str(job_id) / 'model.usdz'
        if not path.is_file():
            raise HTTPException(404, 'AR package not available')
        return FileResponse(path, media_type='model/vnd.usdz+zip')

    @app.get('/jobs/{job_id}/preprocessed')
    def job_preprocessed(job_id: UUID, owner: dict = Depends(require_owner)):
        job(job_id, owner)
        path = store.root / str(job_id) / 'preprocessed.png'
        if not path.is_file():
            raise HTTPException(404, 'preprocessed image missing')
        return FileResponse(path, media_type='image/png')

    @app.get('/jobs/{job_id}')
    def status(job_id: UUID, owner: dict = Depends(require_owner)):
        return job(job_id, owner)

    @app.post('/jobs/{job_id}/retry', status_code=202)
    def retry(job_id: UUID, owner: dict = Depends(require_owner)):
        job(job_id, owner)
        if not store.retry(str(job_id)):
            raise HTTPException(409, 'retry requires failed status and fewer than 3 attempts')
        return job(job_id, owner)

    @app.get('/jobs/{job_id}/model')
    def model(job_id: UUID, owner: dict = Depends(require_owner)):
        if job(job_id, owner)['status'] != 'succeeded':
            raise HTTPException(409, 'model is not ready')
        path = store.root / str(job_id) / 'model.glb'
        if not path.is_file():
            raise HTTPException(404, 'model file missing')
        return FileResponse(path, media_type='model/gltf-binary', filename='model.glb')

    install_dishes(app, store, require_owner, save_upload)
    if public_origin is None:
        public_origin = os.environ.get('MENUAR_PUBLIC_ORIGIN')
    install_menus(app, store, public_origin)
    if showcase_dir is not None:
        app.mount('/', StaticFiles(directory=showcase_dir, html=True), name='showcase')
    return app
