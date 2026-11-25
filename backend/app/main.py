"""Local development API for uploads, durable job status and generated artifacts."""
import io
from hashlib import sha256
import json
import math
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
from ai.plate_outline import pixel_polygon, target_polygons
from ai.level_registry import LEVEL_BY_KEY, segmentation_configured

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
        if segmentation_configured():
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
        def latest_level():
            # The builder already verified the saved Level 2 reconstruction against its run record.
            if segmentation_configured():
                for row in store.list_jobs(preview_owner_id):
                    if (row['generation_level'], row['provider'], row['status']) != ('segmentation', 'triposr', 'succeeded'):
                        continue
                    folder = store.root / row['id']
                    try:
                        record = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
                        if (record.get('generation_level'), record.get('segmentation'), record.get('provider'),
                            record.get('status')) != ('segmentation', 'u2netp', 'triposr', 'succeeded'):
                            continue
                        outputs = [('model.glb', 'mesh_sha256'), ('preprocessed.png', 'input_sha256'),
                                   ('mask.png', 'mask_sha256')]
                        if all(sha256((folder / name).read_bytes()).hexdigest() == record.get(field)
                               for name, field in outputs):
                            return 'segmentation'
                    except (OSError, ValueError, AttributeError):
                        continue
            return 'preprocessing'

        @app.get('/ai/latest/status', include_in_schema=False)
        def latest_status():
            key = latest_level()
            number, name = LEVEL_BY_KEY[key]
            return {'key': key, 'number': number, 'name': name}

        @app.get('/ai/{level}', response_class=HTMLResponse)
        def level_page(level: Literal['latest', 'triposr', 'preprocessing', 'segmentation'], request: Request):
            if level == 'latest':
                level = latest_level()
            if level == 'segmentation' and not segmentation_configured():
                raise HTTPException(503, 'Segmentation checkpoint unavailable')
            return upload_page(request, level)

        @app.get('/level-{key}.html', include_in_schema=False)
        def level_details(key: str, request: Request):
            if key not in LEVEL_BY_KEY:
                raise HTTPException(404)
            return preview_results(request)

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
                          generation_level='triposr', plate_outline=None, segmentation_target='auto'):
        try:
            if generation_level == 'segmentation' and not segmentation_configured():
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
            if segmentation_target != 'auto' and (generation_level != 'segmentation' or plate_outline is None):
                raise HTTPException(422, 'A reviewed food target requires Level 3 and a traced outline')
            if plate_outline is not None:
                if generation_level != 'segmentation':
                    raise HTTPException(422, 'A plate outline requires Level 3')
                try:
                    outline = json.loads(plate_outline)
                    if segmentation_target == 'auto':
                        pixel_polygon(outline, canonical.size)
                    else:
                        target_polygons(outline, canonical.size)
                except (ValueError, RecursionError) as exc:
                    raise HTTPException(422, 'Invalid plate outline') from exc
            job_id = uuid4()
            folder = store.root / str(job_id)
            folder.mkdir()
            try:
                original_name = 'original.png' if expected == 'image/png' else 'original.jpg'
                (folder / original_name).write_bytes(raw)
                canonical.save(folder/'input.png', format='PNG')
                if segmentation_target != 'auto':
                    (folder / 'segmentation-target.json').write_text(json.dumps({
                        'target': segmentation_target, 'method': 'reviewed_polygon', 'outline': outline}))
                elif plate_outline is not None:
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
    def history(owner: dict = Depends(require_owner), level: str | None = None):
        if level is not None and level not in LEVEL_BY_KEY:
            raise HTTPException(404, 'unknown level')
        rows = store.list_jobs(owner['id'])
        history_rows = []
        for row in rows:
            job_id = row['id']
            folder = store.root / job_id
            if level not in (None, 'segmentation', row['generation_level']):
                continue
            row['segmentation_pilots'] = [
                variant for variant in ('segmentation-pilot', 'segmentation-u2netp', 'segmentation-reviewed-plate')
                if (folder / variant / 'comparison.json').is_file()
            ]
            if level == 'segmentation' and row['generation_level'] != level and not row['segmentation_pilots']:
                continue
            row['level_number'] = LEVEL_BY_KEY.get(row['generation_level'], (None, ''))[0]
            row['has_segmentation_pilot'] = 'segmentation-pilot' in row['segmentation_pilots']
            row['has_original'] = any((folder / name).is_file() for name in ('original.png', 'original.jpg'))
            row['reviewed_plate'] = (folder / 'plate-outline.json').is_file()
            target_path = folder / 'segmentation-target.json'
            row['segmentation_target'] = (json.loads(target_path.read_text())['target']
                                          if target_path.is_file() else 'auto') if row['generation_level'] == 'segmentation' else None
            row['has_image'] = row['has_original'] or (folder / 'input.png').is_file()
            row['has_preprocessed'] = (folder / 'preprocessed.png').is_file()
            row['has_model_input'] = row['has_preprocessed'] or (row['generation_level'] == 'triposr'
                                                                and (folder / 'input.png').is_file())
            row['has_mask'] = (folder / 'mask.png').is_file()
            row['has_mesh_density'] = (folder / 'mesh-density' / 'comparison.json').is_file()
            row['has_model'] = row['status'] == 'succeeded' and (folder / 'model.glb').is_file()
            row['has_ar'] = row['has_model'] and (folder / 'model.usdz').is_file()
            if row['name'] and re.fullmatch(r'[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}', row['name'], re.I):
                row['name'] = 'Dish upload'
            review_id = row.pop('review_dish_id')
            publication_id = row.pop('published_dish_id')
            row['published_qr'] = f'/view/dishes/{publication_id}/qr.png' if publication_id and row['has_model'] else None
            row['review_url'] = f'/upload?dish={review_id}' if review_id and local_preview else None
            history_rows.append(row)
        return history_rows

    @app.get('/jobs/{job_id}/measurements')
    def measurements(job_id: UUID, owner: dict = Depends(require_owner)):
        row = job(job_id, owner)
        folder = store.root / str(job_id)
        measures = {}
        if row['status'] == 'succeeded':
            try:
                record = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
                for key in ('vertices', 'faces', 'resolution', 'peak_rss_mib', 'elapsed_seconds'):
                    value = record.get(key)
                    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
                        measures[key] = value
            except (OSError, ValueError, AttributeError):
                pass
            model = folder / 'model.glb'
            if model.is_file():
                measures['glb_bytes'] = model.stat().st_size
        original = next((folder / name for name in ('original.jpg', 'original.png') if (folder / name).is_file()), None)
        measures['original_sha256'] = sha256(original.read_bytes()).hexdigest() if original else None
        return measures

    @app.get('/jobs/{job_id}/model-input')
    def model_input(job_id: UUID, owner: dict = Depends(require_owner)):
        row = job(job_id, owner)
        path = store.root / str(job_id) / ('input.png' if row['generation_level'] == 'triposr' else 'preprocessed.png')
        if not path.is_file():
            raise HTTPException(404, 'model input unavailable')
        return FileResponse(path, media_type='image/png')

    @app.get('/jobs/{job_id}/mask')
    def segmentation_mask(job_id: UUID, owner: dict = Depends(require_owner), automatic: bool = False):
        job(job_id, owner)
        path = store.root / str(job_id) / ('automatic-mask.png' if automatic else 'mask.png')
        if not path.is_file():
            raise HTTPException(404, 'mask unavailable')
        return FileResponse(path, media_type='image/png')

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
    install_menus(app, store, public_origin, preview_owner=require_owner if local_preview else None)
    if showcase_dir is not None:
        app.mount('/', StaticFiles(directory=showcase_dir, html=True), name='showcase')
    return app
