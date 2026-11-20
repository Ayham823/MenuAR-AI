"""Local-only development API: upload, durable job status and mock artifacts."""
import io
import os
from pathlib import Path
import shutil
from uuid import UUID, uuid4
import warnings

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from PIL import Image, UnidentifiedImageError

from backend.app.store import Store

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000


def create_app(data_dir: Path | None = None):
    store = Store(data_dir or Path(os.environ.get('MENUAR_DEMO_DIR', '.local/menuar-demo')))
    app = FastAPI(title='MenuAR local mock prototype', version='0.1')
    app.state.store = store

    def job(job_id: UUID):
        row = store.get(str(job_id))
        if row is None:
            raise HTTPException(404, 'job not found')
        row['model_url'] = f'/jobs/{job_id}/model' if row['status'] == 'succeeded' else None
        return row

    @app.get('/', response_class=HTMLResponse)
    def home():
        return (Path(__file__).parent / 'demo.html').read_text(encoding='utf-8')

    @app.get('/health')
    def health():
        return {'status': 'ok', 'mode': 'mock'}

    @app.post('/jobs', status_code=202)
    async def upload(file: UploadFile):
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
                store.create(str(job_id))
            except Exception:
                shutil.rmtree(folder)
                raise
            return job(job_id)
        finally:
            await file.close()

    @app.get('/jobs/{job_id}')
    def status(job_id: UUID):
        return job(job_id)

    @app.post('/jobs/{job_id}/retry', status_code=202)
    def retry(job_id: UUID):
        job(job_id)
        if not store.retry(str(job_id)):
            raise HTTPException(409, 'retry requires failed status and fewer than 3 attempts')
        return job(job_id)

    @app.get('/jobs/{job_id}/model')
    def model(job_id: UUID):
        if job(job_id)['status'] != 'succeeded':
            raise HTTPException(409, 'model is not ready')
        path = store.root / str(job_id) / 'model.glb'
        if not path.is_file():
            raise HTTPException(404, 'model file missing')
        return FileResponse(path, media_type='model/gltf-binary', filename='mock-model.glb')

    return app
