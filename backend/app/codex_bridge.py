"""Read a submitted DB request and publish code from the current Codex session.

python -m app.codex_bridge list
python -m app.codex_bridge export JOB_ID --out ../codex_jobs/JOB_ID
python -m app.codex_bridge publish JOB_ID --code ../codex_jobs/JOB_ID/measurement.py
"""
import argparse
import json
import shutil
from pathlib import Path
from sqlalchemy import select, update
from .config import Settings
from .db import GenerationJob, ImageAsset, database, now
from .generation import check_code, SYSTEM_PROMPT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('list')
    export = sub.add_parser('export')
    export.add_argument('job_id')
    export.add_argument('--out', required=True)
    publish = sub.add_parser('publish')
    publish.add_argument('job_id')
    publish.add_argument('--code', required=True)
    publish.add_argument('--notes', default='현재 Codex 대화에서 의뢰를 확인하고 작성한 코드야. 실행 전 경계 정의를 검토해줘.')
    args = parser.parse_args()
    settings = Settings()
    engine, factory = database(settings.database_url)
    try:
        with factory() as db:
            if args.action == 'list':
                jobs = db.scalars(select(GenerationJob).where(GenerationJob.state == 'awaiting_codex').order_by(GenerationJob.created_at)).all()
                print(json.dumps([{'id': j.id, 'title': j.snapshot['title'], 'description': j.snapshot['description']} for j in jobs], ensure_ascii=False, indent=2))
                return
            job = db.get(GenerationJob, args.job_id)
            if not job:
                raise SystemExit('Job not found.')
            if args.action == 'export':
                image = db.get(ImageAsset, job.snapshot['image']['id'])
                out = Path(args.out)
                out.mkdir(parents=True, exist_ok=True)
                (out / 'request.json').write_text(json.dumps(job.snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
                shutil.copyfile(settings.storage_dir / 'images' / image.filename, out / ('source' + Path(image.filename).suffix))
                (out / 'generation_contract.txt').write_text(SYSTEM_PROMPT, encoding='utf-8')
                print(json.dumps({'job_id': job.id, 'directory': str(out.resolve()), 'description': job.snapshot['description']}, ensure_ascii=False))
                return
            code = Path(args.code).read_text(encoding='utf-8')
            digest = check_code(code)
            changed = db.execute(update(GenerationJob).where(GenerationJob.id == job.id, GenerationJob.state == 'awaiting_codex')
                                 .values(code=code, code_sha256=digest, generation_notes=args.notes, state='code_ready',
                                         provider='current_codex_conversation', updated_at=now(), error=None))
            if changed.rowcount != 1:
                raise SystemExit('Only an awaiting_codex job can be published; existing artifacts are immutable.')
            db.commit()
            print(json.dumps({'job_id': job.id, 'state': 'code_ready', 'code_sha256': digest, 'executed': False}))
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
