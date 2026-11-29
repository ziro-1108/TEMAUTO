import hashlib
import json
import subprocess
import sys
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import select
from .db import ImageAsset, GenerationJob, ReferenceRun, identifier


def require(db, model, id):
    item = db.get(model, id)
    if item is None:
        raise HTTPException(404, '항목을 찾을 수 없어.')
    return item


def check_coordinates(annotations, image):
    for shape in annotations:
        if shape['type'] == 'ellipse':
            if not (0 <= shape['cx'] <= image.width and 0 <= shape['cy'] <= image.height and
                    0 < shape['rx'] <= image.width and 0 < shape['ry'] <= image.height):
                raise HTTPException(422, '타원이 원본 이미지 범위를 벗어났어.')
        elif any(not (0 <= x <= image.width and 0 <= y <= image.height) for x, y in shape['points']):
            raise HTTPException(422, '그림 좌표가 원본 이미지 범위를 벗어났어.')


def snapshot(db, request, validate=True):
    image = require(db, ImageAsset, request.image_id)
    if validate:
        if not request.description.strip():
            raise HTTPException(422, '측정 설명을 입력해줘.')
        lookup = {a['id']: a for a in request.annotations}
        if lookup.get(request.source_id, {}).get('kind') != 'hole' or lookup.get(request.target_id, {}).get('kind') != 'wave':
            raise HTTPException(422, '기준 Hole과 대상 Wave를 표시하고 선택해줘.')
    check_coordinates(request.annotations, image)
    return {'schema_version': '2.0', 'request_id': request.id, 'request_version': request.version,
            'title': request.title, 'description': request.description,
            'image': {'id': image.id, 'filename': image.name, 'width': image.width, 'height': image.height, 'sha256': image.sha256},
            'coordinate_system': 'original_image_pixels', 'annotation_role': 'search_hint',
            'calibration': {'nm_per_pixel': request.nm_per_pixel, 'source': 'user_entered'},
            'annotations': request.annotations, 'measurement': {'source_id': request.source_id, 'target_id': request.target_id, 'intent': 'described_by_user'}}


def image_info(image):
    return {'id': image.id, 'name': image.name, 'width': image.width, 'height': image.height,
            'sha256': image.sha256, 'url': '/api/images/' + image.id + '/content'}


def job_info(job, include_code=True):
    if job is None:
        return None
    result = {'id': job.id, 'request_id': job.request_id, 'state': job.state, 'provider': job.provider,
              'notes': job.generation_notes, 'error': job.error, 'code_sha256': job.code_sha256,
              'created_at': job.created_at.isoformat() + 'Z', 'updated_at': job.updated_at.isoformat() + 'Z',
              'execution_status': 'not_executed'}
    if include_code:
        result['code'] = job.code
    return result


def request_info(db, request, detail=True):
    job = db.scalar(select(GenerationJob).where(GenerationJob.request_id == request.id))
    result = {'id': request.id, 'image_id': request.image_id, 'title': request.title,
              'state': request.state, 'version': request.version,
              'updated_at': request.updated_at.isoformat() + 'Z', 'job': job_info(job, detail)}
    if detail:
        result.update(description=request.description, annotations=request.annotations,
                      source_id=request.source_id, target_id=request.target_id, nm_per_pixel=request.nm_per_pixel,
                      image=image_info(require(db, ImageAsset, request.image_id)))
        run = db.scalar(select(ReferenceRun).where(ReferenceRun.request_id == request.id,
                        ReferenceRun.request_version == request.version).order_by(ReferenceRun.created_at.desc()).limit(1))
        result['reference_run'] = {'id': run.id, 'result': run.result, 'overlay_url': '/api/reference-runs/' + run.id + '/overlay'} if run else None
    return result


def run_reference(settings, db, request):
    """Execute ONLY the bundled algorithm. No generated source is executed here."""
    spec = snapshot(db, request)
    image = require(db, ImageAsset, request.image_id)
    run_id = identifier()
    output = settings.storage_dir / 'runs' / run_id
    output.mkdir(parents=True)
    request_file = output / 'request.json'
    request_file.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
    code = Path(__file__).parent / 'reference' / 'measure_hole_wave.py'
    command = [sys.executable, str(code), '--image', str(settings.storage_dir / 'images' / image.filename),
               '--request', str(request_file), '--out', str(output)]
    try:
        process = subprocess.run(command, capture_output=True, timeout=45)
        result_file = output / 'result.json'
        result = json.loads(result_file.read_text('utf-8')) if result_file.exists() else {'status': 'failed', 'error': '검출 프로그램 실행 실패'}
        if process.returncode != 0 and result.get('status') == 'succeeded':
            result = {'status': 'failed', 'error': '프로그램이 정상 종료되지 않았어.'}
    except subprocess.TimeoutExpired:
        result = {'status': 'failed', 'error': '45초 제한을 초과했어.'}
    result['producer'] = 'bundled_reference_code'
    result['code_sha256'] = hashlib.sha256(code.read_bytes()).hexdigest()
    row = ReferenceRun(id=run_id, request_id=request.id, request_version=request.version, result=result)
    db.add(row)
    db.commit()
    return {'id': run_id, 'result': result, 'overlay_url': '/api/reference-runs/' + run_id + '/overlay'}
