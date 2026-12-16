"""
TokensTransfer — Auth routes
POST /auth/register        → sends verification email
GET  /auth/verify          → activates account, sends API key
POST /auth/login           → returns JWT
GET  /auth/google          → Google OAuth redirect
GET  /auth/google/callback → Google OAuth callback
GET  /auth/me              → current user
POST /auth/rotate-key      → regenerate API key
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from auth import (
    hash_password, verify_password, create_access_token,
    get_user_by_email, get_current_user,
)
from config import settings
from database import User, get_db, generate_api_key, generate_verification_token
from services.email_service import send_verification_email, send_api_key_email

router = APIRouter(prefix="/auth", tags=["Auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    api_key: str


@router.post("/register", status_code=201)
async def register(
    req: RegisterRequest,
    bg: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    existing = await get_user_by_email(db, req.email)
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    # Check username uniqueness
    r = await db.execute(select(User).where(User.username == req.username))
    if r.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Username already taken")

    verification_token = generate_verification_token()
    user = User(
        email=req.email,
        username=req.username,
        hashed_password=hash_password(req.password),
        verification_token=verification_token,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Generate API key immediately (no email verification required)
    user.api_key = generate_api_key()
    await db.commit()
    await db.refresh(user)

    return {
        "message": "Registration successful. You can now sign in.",
        "email": req.email,
        "api_key": user.api_key,
    }


@router.get("/verify")
async def verify_email(
    token: str,
    bg: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    from auth import get_user_by_verification_token
    user = await get_user_by_verification_token(db, token)
    if not user:
        raise HTTPException(status_code=404, detail="Invalid or expired verification token")

    api_key = generate_api_key()
    user.is_active = True
    user.is_verified = True
    user.api_key = api_key
    user.verification_token = None
    user.updated_at = datetime.utcnow()
    await db.commit()

    bg.add_task(send_api_key_email, user.email, user.username, api_key)

    return {
        "message": "Email verified! Your API key has been sent to your email.",
        "api_key": api_key,  # Also returned here for convenience
    }


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await get_user_by_email(db, req.email)
    if not user or not verify_password(req.password, user.hashed_password or ""):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Email not verified")

    token = create_access_token({"sub": user.email})
    return TokenResponse(access_token=token, api_key=user.api_key or "")


@router.get("/me")
async def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "username": current_user.username,
        "plan": current_user.plan,
        "api_key": current_user.api_key,
        "stats": {
            "total_requests": current_user.total_requests,
            "tokens_original": current_user.total_tokens_original,
            "tokens_compressed": current_user.total_tokens_compressed,
            "tokens_saved": current_user.total_tokens_saved,
            "savings_percent": round(
                current_user.total_tokens_saved / max(1, current_user.total_tokens_original) * 100, 1
            ),
        },
        "created_at": current_user.created_at.isoformat(),
    }


@router.get("/google")
async def google_login():
    """Redirect user to Google OAuth consent screen."""
    if not settings.google_client_id:
        raise HTTPException(status_code=501, detail="Google OAuth not configured")
    import urllib.parse
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
    }
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
    return RedirectResponse(url=url)


@router.get("/google/callback")
async def google_callback(code: str, db: AsyncSession = Depends(get_db)):
    """Handle Google OAuth callback, create/find user, return token."""
    if not settings.google_client_id:
        raise HTTPException(status_code=501, detail="Google OAuth not configured")
    import httpx

    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Google token exchange failed")
        token_data = token_resp.json()

        info_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {token_data['access_token']}"},
        )
        if info_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to get Google user info")
        google_user = info_resp.json()

    google_id = google_user.get("id")
    email = google_user.get("email")
    name = google_user.get("name", "").replace(" ", "_").lower()[:20] or "user"

    user = await db.execute(select(User).where(User.google_id == google_id))
    user = user.scalar_one_or_none()
    if not user:
        user = await get_user_by_email(db, email)
        if user:
            user.google_id = google_id
            user.is_active = True
            user.is_verified = True
        else:
            username = name
            base = username
            counter = 1
            while (await db.execute(select(User).where(User.username == username))).scalar_one_or_none():
                username = f"{base}{counter}"
                counter += 1
            user = User(
                email=email,
                username=username,
                hashed_password=None,
                api_key=generate_api_key(),
                google_id=google_id,
                is_active=True,
                is_verified=True,
            )
            db.add(user)
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token({"sub": user.email})
    return RedirectResponse(
        url=f"{settings.frontend_url}/dashboard.html?token={access_token}&key={user.api_key}"
    )


@router.post("/rotate-key")
async def rotate_api_key(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.api_key = generate_api_key()
    current_user.updated_at = datetime.utcnow()
    await db.commit()
    return {"api_key": current_user.api_key, "message": "API key rotated successfully"}
