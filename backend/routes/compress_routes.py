"""
TokensTransfer — Compression routes

POST /compress           → compress text with LLMLingua-2
POST /compress/pipeline  → compress + translate (full pipeline)
GET  /compress/status    → model status
"""
from datetime import datetime, timedelta
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user
from database import User, CompressionLog, get_db
from services import compressor as comp_svc
from services.translation_client import translate_for_savings, check_translation_service

router = APIRouter(prefix="/compress", tags=["Compression"])


class CompressRequest(BaseModel):
    text: str = Field(..., min_length=10, description="Text to compress")
    target_token: Optional[int] = Field(None, ge=10, le=10000, description="Target token count")
    rate: Optional[float] = Field(None, ge=0.05, le=0.95, description="Fraction of tokens to keep (0.0-1.0)")
    force_tokens: Optional[list] = Field(None, description="Tokens to always preserve")

    class Config:
        json_schema_extra = {
            "example": {
                "text": "You are a helpful assistant. Given the following context about machine learning...",
                "target_token": 150,
            }
        }


class PipelineRequest(BaseModel):
    text: str = Field(..., min_length=10)
    target_token: Optional[int] = Field(None, ge=10, le=10000)
    rate: Optional[float] = Field(None, ge=0.05, le=0.95)
    use_tokinensis: bool = Field(False, description="Apply Tokinensis encoding after compression")
    tokinensis_version: int = Field(2, ge=1, le=2)
    translation_api_key: Optional[str] = Field(None, description="API key for TokenTranslation service")


@router.post("")
async def compress(
    req: CompressRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Compress text using LLMLingua-2 semantic compression.

    - **target_token**: Compress to approximately this many tokens
    - **rate**: Alternatively, keep this fraction of tokens (0.3 = keep 30%)
    - **force_tokens**: List of tokens/phrases that must be preserved

    Returns compressed text with full token savings metrics.
    """
    target = req.target_token or 300
    result = comp_svc.compress_text(
        text=req.text,
        target_token=target,
        rate=req.rate,
        force_tokens=req.force_tokens,
    )

    # Update user stats
    current_user.total_requests += 1
    current_user.total_tokens_original += result["tokens_original"]
    current_user.total_tokens_compressed += result["tokens_compressed"]
    current_user.total_tokens_saved += result["tokens_saved"]

    # Log
    log = CompressionLog(
        user_id=current_user.id,
        tokens_original=result["tokens_original"],
        tokens_compressed=result["tokens_compressed"],
        tokens_saved=result["tokens_saved"],
        compression_ratio=result["compression_ratio"],
        target_ratio=req.rate,
        pipeline_used=False,
        total_tokens_saved=result["tokens_saved"],
        processing_time_ms=result["processing_time_ms"],
        model_used=result["method"],
    )
    db.add(log)
    await db.commit()

    return {
        "compressed_text": result["compressed_prompt"],
        "metrics": {
            "tokens_original": result["tokens_original"],
            "tokens_compressed": result["tokens_compressed"],
            "tokens_saved": result["tokens_saved"],
            "compression_ratio": f"{result['compression_ratio']}x",
            "savings_percent": result["savings_percent"],
            "processing_time_ms": result["processing_time_ms"],
            "method": result["method"],
        },
    }


@router.post("/pipeline")
async def compress_pipeline(
    req: PipelineRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Full optimization pipeline: LLMLingua-2 compression → TokenTranslation language optimization.

    Step 1: Semantic compression via LLMLingua-2 (removes redundant tokens)
    Step 2: Language optimization via TokenTranslation (translates to most token-efficient language)
    Step 3: Optional Tokinensis encoding (proprietary ultra-efficient encoding)

    Combined savings can reach 25-40x vs unoptimized prompts.
    """
    # Step 1: LLMLingua-2 compression
    target = req.target_token or 300
    compress_result = comp_svc.compress_text(
        text=req.text,
        target_token=target,
        rate=req.rate,
    )

    compressed_text = compress_result["compressed_prompt"]
    tokens_after_compress = compress_result["tokens_compressed"]
    translation_result = None
    translation_tokens_saved = 0
    final_text = compressed_text

    # Step 2: TokenTranslation (if api key provided)
    if req.translation_api_key:
        translation_result = await translate_for_savings(
            text=compressed_text,
            api_key=req.translation_api_key,
            use_tokinensis=req.use_tokinensis,
            tokinensis_version=req.tokinensis_version,
        )
        if translation_result:
            final_text = translation_result.get("optimized_text", compressed_text)
            translation_tokens_saved = translation_result.get("tokens_saved", 0)

    from services.compressor import count_tokens
    tokens_final = count_tokens(final_text)
    total_saved = compress_result["tokens_original"] - tokens_final
    total_ratio = round(compress_result["tokens_original"] / max(1, tokens_final), 2)
    total_savings_pct = round(total_saved / max(1, compress_result["tokens_original"]) * 100, 1)

    # Update user stats
    current_user.total_requests += 1
    current_user.total_tokens_original += compress_result["tokens_original"]
    current_user.total_tokens_compressed += tokens_final
    current_user.total_tokens_saved += total_saved

    log = CompressionLog(
        user_id=current_user.id,
        tokens_original=compress_result["tokens_original"],
        tokens_compressed=tokens_final,
        tokens_saved=compress_result["tokens_saved"],
        compression_ratio=total_ratio,
        pipeline_used=True,
        translation_tokens_saved=translation_tokens_saved,
        total_tokens_saved=total_saved,
        processing_time_ms=compress_result["processing_time_ms"],
        model_used=compress_result["method"],
    )
    db.add(log)
    await db.commit()

    return {
        "final_text": final_text,
        "pipeline_steps": {
            "step1_llmlingua2": {
                "output": compressed_text,
                "tokens_in": compress_result["tokens_original"],
                "tokens_out": tokens_after_compress,
                "saved": compress_result["tokens_saved"],
                "method": compress_result["method"],
            },
            "step2_translation": {
                "applied": translation_result is not None,
                "tokens_out": tokens_final if translation_result else tokens_after_compress,
                "saved": translation_tokens_saved,
                "target_lang": translation_result.get("target_lang") if translation_result else None,
                "tokinensis_applied": translation_result.get("tokinensis_applied") if translation_result else False,
            },
        },
        "total_metrics": {
            "tokens_original": compress_result["tokens_original"],
            "tokens_final": tokens_final,
            "tokens_saved": total_saved,
            "total_ratio": f"{total_ratio}x",
            "savings_percent": total_savings_pct,
        },
    }



# Public Demo (no auth, rate-limited by IP)
_demo_requests = defaultdict(list)
DEMO_LIMIT = 10
DEMO_WINDOW = timedelta(hours=1)


class DemoCompressRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=2000)
    rate: float = Field(0.3, ge=0.1, le=0.9)


@router.post("/demo")
async def demo_compress(req: DemoCompressRequest, request: Request):
    """Public demo endpoint - no API key needed. Rate-limited to 10 req/IP/hour."""
    ip = request.client.host
    now = datetime.utcnow()
    _demo_requests[ip] = [t for t in _demo_requests[ip] if now - t < DEMO_WINDOW]
    if len(_demo_requests[ip]) >= DEMO_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Demo limit reached ({DEMO_LIMIT} requests/hour). Sign up for unlimited access."
        )
    _demo_requests[ip].append(now)
    result = comp_svc.compress_text(
        text=req.text,
        target_token=None,
        rate=req.rate,
        force_tokens=None,
    )
    return {
        "compressed_text": result["compressed_prompt"],
        "metrics": {
            "tokens_original": result["tokens_original"],
            "tokens_compressed": result["tokens_compressed"],
            "tokens_saved": result["tokens_saved"],
            "compression_ratio": f"{result['compression_ratio']}x",
            "savings_percent": result["savings_percent"],
            "processing_time_ms": result["processing_time_ms"],
            "method": result["method"],
        },
        "demo": True,
        "note": "Sign up for unlimited access and full dashboard.",
    }


@router.get("/status")
async def model_status():
    """Check LLMLingua-2 model loading status and TokenTranslation availability."""
    model = comp_svc.get_model_status()
    translation = await check_translation_service()
    return {
        "compressor": model,
        "translation_service": translation,
    }
