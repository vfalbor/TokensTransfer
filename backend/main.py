"""
TokensTransfer — FastAPI Application Entry Point
Token compression API powered by LLMLingua-2
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from config import settings
from database import init_db
from routes.auth_routes import router as auth_router
from routes.compress_routes import router as compress_router
from routes.stats_routes import router as stats_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("tokenstransfer")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting TokensTransfer API...")
    await init_db()
    logger.info("Database initialized.")
    # Warm up compressor in background
    import asyncio
    asyncio.create_task(_warmup_compressor())
    yield
    logger.info("TokensTransfer shutdown.")


async def _warmup_compressor():
    """Load LLMLingua-2 model in background at startup."""
    import asyncio
    await asyncio.sleep(2)  # Let the server start first
    from services.compressor import _load_model
    logger.info("Pre-loading LLMLingua-2 model...")
    _load_model()


app = FastAPI(
    title="TokensTransfer API",
    description=(
        "Reduce LLM token costs by up to 95% using LLMLingua-2 semantic compression. "
        "Optionally combine with language optimization via TokenTranslation for maximum savings."
    ),
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(auth_router)
app.include_router(compress_router)
app.include_router(stats_router)


@app.get("/health")
async def health():
    from services.compressor import get_model_status
    return {
        "status": "ok",
        "version": settings.app_version,
        "model": get_model_status(),
    }


@app.get("/api/info")
async def info():
    return {
        "name": "TokensTransfer",
        "version": settings.app_version,
        "description": "LLM token compression API",
        "endpoints": {
            "compress": "POST /compress",
            "pipeline": "POST /compress/pipeline",
            "register": "POST /auth/register",
            "verify": "GET /auth/verify?token=...",
            "login": "POST /auth/login",
            "stats": "GET /stats",
            "docs": "/api/docs",
        },
    }


# Serve frontend (catch-all must be last)
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8090,
        reload=settings.debug,
        workers=1,
    )
