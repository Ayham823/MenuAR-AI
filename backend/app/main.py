"""Local development API for uploads, durable job status and generated artifacts."""
import io
import os
from pathlib import Path
import shutil
from uuid import UUID, uuid4
import warnings

from fastapi import FastAPI, HTTPException, Request, UploadFile, Depends
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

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
        page = Path(__file__).with_name('demo.html').read_text(encoding='utf-8')
        if preview_owner_id is None:
            return HTMLResponse(page)
        if request.headers.get('sec-fetch-site') == 'cross-site':
            raise HTTPException(403, 'open the preview from its local home page')
        response = HTMLResponse(page.replace('<html lang="ar"', '<html data-local-preview lang="ar"', 1))
        owner = store.owner_for_session(request.cookies.get(session_cookie))
        if owner is None or owner['id'] != preview_owner_id:
            set_owner_session(store, preview_owner_id, request, response, cookie_name=session_cookie)
        return response

    @app.get('/health')
    def health():
        return {'status': 'ok', 'mode': 'local'}

    async def save_upload(file: UploadFile, owner: dict, dish_id=None, *, plate_diameter_cm=None):
        try:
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
                        canonical = source.convert('RGB')
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
                raise HTTPException(415, 'invalid or unsupported image')
            job_id = uuid4()
            folder = store.root / str(job_id)
            folder.mkdir()
            try:
                canonical.save(folder/'input.png', format='PNG')
                store.create(str(job_id), owner['id'], dish_id, plate_diameter_cm=plate_diameter_cm)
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
