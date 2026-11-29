from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, String, Text, Integer, Float, JSON, DateTime, ForeignKey
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def identifier():
    return uuid4().hex


class Base(DeclarativeBase):
    pass


class ImageAsset(Base):
    __tablename__ = 'image_assets'
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=identifier)
    name: Mapped[str] = mapped_column(String(255))
    filename: Mapped[str] = mapped_column(String(80), unique=True)
    media_type: Mapped[str] = mapped_column(String(40))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class MeasurementRequest(Base):
    __tablename__ = 'measurement_requests'
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=identifier)
    image_id: Mapped[str] = mapped_column(ForeignKey('image_assets.id'))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    annotations: Mapped[list] = mapped_column(JSON, default=list)
    source_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    nm_per_pixel: Mapped[float | None] = mapped_column(Float, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    state: Mapped[str] = mapped_column(String(30), default='draft', index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class GenerationJob(Base):
    __tablename__ = 'generation_jobs'
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=identifier)
    request_id: Mapped[str] = mapped_column(ForeignKey('measurement_requests.id'), unique=True)
    state: Mapped[str] = mapped_column(String(30), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    snapshot: Mapped[dict] = mapped_column(JSON)
    code: Mapped[str | None] = mapped_column(Text().with_variant(LONGTEXT(), 'mysql'), nullable=True)
    code_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class ReferenceRun(Base):
    __tablename__ = 'reference_runs'
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=identifier)
    request_id: Mapped[str] = mapped_column(ForeignKey('measurement_requests.id'), index=True)
    request_version: Mapped[int] = mapped_column(Integer)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


def database(url):
    kwargs = {'pool_pre_ping': True, 'pool_recycle': 1800}
    if url.startswith('sqlite'):
        kwargs['connect_args'] = {'check_same_thread': False}
    engine = create_engine(url, **kwargs)
    return engine, sessionmaker(engine, expire_on_commit=False)
