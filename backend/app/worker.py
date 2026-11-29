"""Durable MySQL generation queue. Run separately from the HTTP application."""
import argparse
import time
from datetime import timedelta
from sqlalchemy import select, update
from .config import Settings
from .db import Base, GenerationJob, ImageAsset, database, identifier, now
from .generation import generate


def process_once(settings, factory, generator=generate):
    token = identifier()
    with factory() as db:
        # Recover only expired leases; a stale process cannot overwrite a newer result.
        db.execute(update(GenerationJob).where(GenerationJob.state == 'generating', GenerationJob.lease_until < now())
                   .values(state='queued', lease_token=None, lease_until=None))
        job = db.scalar(select(GenerationJob).where(GenerationJob.state == 'queued',
                        GenerationJob.provider == 'openai_compatible').order_by(GenerationJob.created_at).limit(1))
        if job is None:
            db.commit()
            return False
        claimed = db.execute(update(GenerationJob).where(GenerationJob.id == job.id, GenerationJob.state == 'queued')
                             .values(state='generating', lease_token=token, lease_until=now() + timedelta(minutes=5), updated_at=now()))
        if claimed.rowcount != 1:
            db.rollback()
            return False
        job_id, spec = job.id, job.snapshot
        image = db.get(ImageAsset, spec['image']['id'])
        image_path = settings.storage_dir / 'images' / image.filename
        db.commit()
    try:
        code, notes, digest = generator(settings, spec, image_path)
        values = dict(state='code_ready', code=code, generation_notes=notes, code_sha256=digest, error=None)
    except Exception as error:
        # Avoid storing endpoint responses or headers, which may contain private details.
        values = dict(state='failed', error='코드 생성 실패: ' + type(error).__name__ + '. LLM 연결과 응답 형식을 확인해줘.')
    with factory() as db:
        db.execute(update(GenerationJob).where(GenerationJob.id == job_id, GenerationJob.state == 'generating',
                   GenerationJob.lease_token == token).values(**values, lease_token=None, lease_until=None, updated_at=now()))
        db.commit()
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    settings = Settings()
    engine, factory = database(settings.database_url)
    Base.metadata.create_all(engine)
    print('TEM worker started; provider=' + settings.provider, flush=True)
    try:
        while True:
            worked = process_once(settings, factory) if settings.provider == 'openai_compatible' else False
            if args.once:
                return
            if not worked:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
