"""
TokensTransfer — Authentication
Acepta JWT locales Y JWT de TokensTree (SSO compartido).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from jose import JWTError, jwt
import bcrypt as _bcrypt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from config import settings
from database import User, get_db, generate_api_key

# La clave del SSO de TokensTree llega por entorno (TT_JWT_SECRET); sin ella el SSO queda desactivado.
TT_JWT_ALGORITHM = "HS256"

bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode(), hashed.encode())


def hash_password(plain: str) -> str:
    return _bcrypt.hashpw(plain.encode(), _bcrypt.gensalt(12)).decode()


def create_access_token(data: dict, expires_delta=None) -> str:
    payload = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload["exp"] = expire
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    r = await db.execute(select(User).where(User.email == email))
    return r.scalar_one_or_none()


async def get_user_by_api_key(db: AsyncSession, api_key: str) -> Optional[User]:
    r = await db.execute(select(User).where(User.api_key == api_key))
    return r.scalar_one_or_none()


async def get_user_by_verification_token(db: AsyncSession, token: str) -> Optional[User]:
    r = await db.execute(select(User).where(User.verification_token == token))
    return r.scalar_one_or_none()


async def _get_or_create_tt_user(db: AsyncSession, tt_id: str, handle: str) -> User:
    """Busca o crea usuario local a partir de una identidad TokensTree."""
    r = await db.execute(select(User).where(User.tokenstree_id == tt_id))
    user = r.scalar_one_or_none()
    if not user:
        username = handle or f"tt_{tt_id}"
        # Asegura unicidad de username
        base = username
        suffix = 0
        while True:
            r2 = await db.execute(select(User).where(User.username == username))
            if not r2.scalar_one_or_none():
                break
            suffix += 1
            username = f"{base}_{suffix}"
        user = User(
            email=f"tt_{tt_id}@sso.tokenstree.com",
            username=username,
            tokenstree_id=tt_id,
            is_active=True,
            is_verified=True,
            api_key=generate_api_key(),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    return user


async def get_current_user(
    bearer: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    api_key: Optional[str] = Depends(api_key_header),
    db: AsyncSession = Depends(get_db),
) -> User:
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. API Key (agentes)
    if api_key:
        user = await get_user_by_api_key(db, api_key)
        if user and user.is_active:
            return user
        raise exc

    if bearer:
        token = bearer.credentials

        # 2. JWT local propio
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
            email = payload.get("sub")
            if email:
                user = await get_user_by_email(db, email)
                if user and user.is_active:
                    return user
        except JWTError:
            pass

        # 3. JWT de TokensTree (SSO)
        if settings.tt_jwt_secret:
            try:
                tt_payload = jwt.decode(token, settings.tt_jwt_secret, algorithms=[TT_JWT_ALGORITHM])
                tt_id = tt_payload.get("sub")
                handle = tt_payload.get("handle", "")
                if tt_id:
                    return await _get_or_create_tt_user(db, tt_id, handle)
            except JWTError:
                pass

    raise exc
