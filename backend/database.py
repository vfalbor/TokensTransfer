"""
TokensTransfer — Database models and session management
"""
import secrets
import string
from datetime import datetime

from sqlalchemy import (
    Column, String, Integer, Boolean, DateTime, Float, Text, Index
)
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from config import settings

engine = create_async_engine(settings.database_url, echo=settings.debug)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=True)
    hashed_password = Column(String(255), nullable=True)
    api_key = Column(String(64), unique=True, nullable=True, index=True)
    is_active = Column(Boolean, default=False)  # Requires email verification
    is_verified = Column(Boolean, default=False)
    verification_token = Column(String(128), nullable=True, index=True)
    plan = Column(String(32), default="free")  # free, pro, enterprise

    # Usage stats
    total_requests = Column(Integer, default=0)
    total_tokens_original = Column(Integer, default=0)
    total_tokens_compressed = Column(Integer, default=0)
    total_tokens_saved = Column(Integer, default=0)

    google_id = Column(String(64), unique=True, nullable=True, index=True)
    tokenstree_id = Column(String(64), unique=True, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CompressionLog(Base):
    __tablename__ = "compression_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    tokens_original = Column(Integer, nullable=False)
    tokens_compressed = Column(Integer, nullable=False)
    tokens_saved = Column(Integer, nullable=False)
    compression_ratio = Column(Float, nullable=False)
    target_ratio = Column(Float, nullable=True)
    pipeline_used = Column(Boolean, default=False)  # True if compress+translate
    translation_tokens_saved = Column(Integer, default=0)
    total_tokens_saved = Column(Integer, default=0)
    processing_time_ms = Column(Integer, nullable=True)
    model_used = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


__all_indexes__ = [
    Index("ix_compression_logs_user_created", CompressionLog.user_id, CompressionLog.created_at),
]


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def generate_api_key() -> str:
    alphabet = string.ascii_letters + string.digits
    return "tt_" + "".join(secrets.choice(alphabet) for _ in range(48))


def generate_verification_token() -> str:
    return secrets.token_urlsafe(40)
