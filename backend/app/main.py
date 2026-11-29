import hashlib
import os
from contextlib import asynccontextmanager
from pathlib import Path
os.environ.setdefault('OPENCV_IO_MAX_IMAGE_PIXELS', '40000000')
import cv2
import numpy as np
from fastapi import FastAPI, UploadFile, HTTPException, Depends, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, update, text
from .config import Settings
from .db import Base, ImageAsset, MeasurementRequest, GenerationJob, ReferenceRun, database, identifier, now
from .schemas import Draft, DraftUpdate, Submit
from .services import require, check_coordinates, snapshot, image_info, request_info, job_info, run_reference


def create_app(settings=None):
    settings = settings or Settings()
    engine, factory = database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app):
        (settings.storage_dir / 'images').mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(engine)
        yield
        engine.dispose()

    app = FastAPI(title='TEM Measurement Requests', version='1.0.0', lifespan=lifespan)
    app.state.settings, app.state.engine, app.state.session = settings, engine, factory

    def session():
        with factory() as db:
            yield db

    @app.middleware('http')
    async def same_origin(request: Request, call_next):
        # Dev frontend proxies /api to this app, so a single browser origin suffices.
        origin = request.headers.get('origin')
        if origin and request.method not in ('GET', 'HEAD', 'OPTIONS'):
            from urllib.parse import urlsplit
            if urlsplit(origin).netloc != request.headers.get('host'):
                return Response('Cross-origin writes are disabled.', status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/api/health')
    def health(db=Depends(session)):
        db.execute(text('SELECT 1'))
        return {'status': 'ok', 'database': engine.dialect.name, 'generation_provider': settings.provider,
                'automatic_generation': settings.provider == 'openai_compatible', 'automatic_execution': False}

    @app.post('/api/images', status_code=201)
    async def upload(file: UploadFile, db=Depends(session)):
        try:
            raw = bytearray()
            while chunk := await file.read(1024 * 1024):
                raw.extend(chunk)
                if len(raw) > settings.max_upload:
                    raise HTTPException(413, '이미지는 40 MB 이하로 올려줘.')
            if raw.startswith(b'\x89PNG\r\n\x1a\n'):
                extension, mime = '.png', 'image/png'
            elif raw.startswith(b'\xff\xd8\xff'):
                extension, mime = '.jpg', 'image/jpeg'
            elif raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
                extension, mime = '.webp', 'image/webp'
            else:
                raise HTTPException(415, 'PNG, JPG, WebP 원본을 사용해줘.')
            try:
                decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
            except cv2.error:
                decoded = None
            if decoded is None:
                raise HTTPException(422, '이미지를 읽을 수 없어.')
            height, width = decoded.shape
            if width * height > settings.max_pixels or max(width, height) > 16000:
                raise HTTPException(413, '최대 4,000만 픽셀, 한 변 16,000 픽셀이야.')
            id = identifier()
            filename = id + extension
            path = settings.storage_dir / 'images' / filename
            path.write_bytes(raw)
            image = ImageAsset(id=id, name=Path((file.filename or 'image').replace('\\', '/')).name[:255], filename=filename,
                               media_type=mime, width=width, height=height, sha256=hashlib.sha256(raw).hexdigest())
            try:
                db.add(image)
                db.commit()
            except Exception:
                path.unlink(missing_ok=True)
                raise
            return image_info(image)
        finally:
            await file.close()

    @app.get('/api/images/{id}/content')
    def image_content(id: str, db=Depends(session)):
        image = require(db, ImageAsset, id)
        return FileResponse(settings.storage_dir / 'images' / image.filename, media_type=image.media_type)

    @app.post('/api/requests', status_code=201)
    def create_request(payload: Draft, db=Depends(session)):
        image = require(db, ImageAsset, payload.image_id)
        values = payload.model_dump(mode='json')
        check_coordinates(values['annotations'], image)
        row = MeasurementRequest(**values)
        db.add(row)
        db.commit()
        return request_info(db, row)

    @app.get('/api/requests')
    def list_requests(db=Depends(session)):
        rows = db.scalars(select(MeasurementRequest).order_by(MeasurementRequest.updated_at.desc()).limit(100)).all()
        return {'items': [request_info(db, row, False) for row in rows]}

    @app.get('/api/requests/{id}')
    def get_request(id: str, db=Depends(session)):
        return request_info(db, require(db, MeasurementRequest, id))

    @app.patch('/api/requests/{id}')
    def save_request(id: str, payload: DraftUpdate, db=Depends(session)):
        row = require(db, MeasurementRequest, id)
        if row.state != 'draft':
            raise HTTPException(409, '제출한 의뢰는 고정돼. 수정 의뢰를 새로 만들어줘.')
        image = require(db, ImageAsset, payload.image_id)
        values = payload.model_dump(mode='json', exclude={'version'})
        check_coordinates(values['annotations'], image)
        changed = db.execute(update(MeasurementRequest).where(MeasurementRequest.id == id,
                             MeasurementRequest.version == payload.version, MeasurementRequest.state == 'draft')
                             .values(**values, version=payload.version + 1, updated_at=now()))
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, '다른 창에서 변경됐어. 의뢰를 다시 열어줘.')
        db.commit()
        db.expire_all()
        return request_info(db, require(db, MeasurementRequest, id))

    @app.post('/api/requests/{id}/submit')
    def submit(id: str, payload: Submit, db=Depends(session)):
        # Locking plus the unique request_id on jobs makes repeated submits idempotent.
        row = db.scalar(select(MeasurementRequest).where(MeasurementRequest.id == id).with_for_update())
        if row is None:
            raise HTTPException(404, '의뢰를 찾을 수 없어.')
        existing = db.scalar(select(GenerationJob).where(GenerationJob.request_id == id))
        if existing:
            return job_info(existing)
        if row.version != payload.version:
            raise HTTPException(409, '저장된 버전이 달라. 의뢰를 다시 열어줘.')
        spec = snapshot(db, row)
        job = GenerationJob(request_id=id, state='awaiting_codex' if settings.provider == 'codex' else 'queued',
                            provider=settings.provider, snapshot=spec)
        row.state = 'submitted'
        db.add(job)
        db.commit()
        return job_info(job)

    @app.post('/api/requests/{id}/clone', status_code=201)
    def clone_request(id: str, db=Depends(session)):
        old = require(db, MeasurementRequest, id)
        fields = {key: getattr(old, key) for key in Draft.model_fields}
        fields['title'] = (old.title + ' · 수정')[:200]
        row = MeasurementRequest(**fields)
        db.add(row)
        db.commit()
        return request_info(db, row)

    @app.get('/api/jobs/{id}')
    def get_job(id: str, db=Depends(session)):
        return job_info(require(db, GenerationJob, id))

    @app.get('/api/jobs/{id}/code')
    def download_code(id: str, db=Depends(session)):
        job = require(db, GenerationJob, id)
        if not job.code:
            raise HTTPException(404, '아직 생성된 코드가 없어.')
        return Response(job.code, media_type='text/x-python; charset=utf-8',
                        headers={'Content-Disposition': 'attachment; filename="measurement.py"'})

    @app.get('/api/requests/{id}/export')
    def export_request(id: str, db=Depends(session)):
        row = require(db, MeasurementRequest, id)
        return snapshot(db, row, validate=False)

    @app.post('/api/requests/{id}/reference-test')
    def reference_test(id: str, db=Depends(session)):
        return run_reference(settings, db, require(db, MeasurementRequest, id))

    @app.get('/api/reference-runs/{id}/overlay')
    def reference_overlay(id: str, db=Depends(session)):
        row = require(db, ReferenceRun, id)
        path = settings.storage_dir / 'runs' / row.id / 'overlay.png'
        if not path.is_file():
            raise HTTPException(404, '검출에 성공한 결과 이미지가 없어.')
        return FileResponse(path, media_type='image/png')

    # Unknown API paths must never fall through to the frontend.
    @app.api_route('/api/{path:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
    def missing_api(path: str):
        raise HTTPException(404, 'Unknown API endpoint')

    if settings.frontend_dir.is_dir():
        app.mount('/', StaticFiles(directory=settings.frontend_dir, html=True), name='frontend')
    return app
