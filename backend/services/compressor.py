"""
TokensTransfer — LLMLingua-2 Compression Service

Wraps the LLMLingua-2 PromptCompressor with lazy loading,
metrics tracking, and graceful fallback.
"""
import logging
import time
from typing import Optional

import tiktoken

logger = logging.getLogger("tokenstransfer.compressor")

_compressor = None
_model_loading = False
_model_failed = False
_model_failed_at = 0.0
_RETRY_COOLDOWN_S = 600  # re-probe the model 10 min after a failed load

_enc = None


def _get_encoder():
    global _enc
    if _enc is None:
        _enc = tiktoken.get_encoding("cl100k_base")
    return _enc


def count_tokens(text: str) -> int:
    return len(_get_encoder().encode(text))


def _load_model():
    """Lazy-load LLMLingua-2 model on first use."""
    global _compressor, _model_loading, _model_failed, _model_failed_at
    if _model_failed and (time.monotonic() - _model_failed_at) >= _RETRY_COOLDOWN_S:
        # Environment problems (missing deps, memory pressure) can heal between
        # boots; a permanent flag turned one bad load into a 5-day outage once.
        _model_failed = False
    if _compressor is not None or _model_failed:
        return _compressor

    if _model_loading:
        # Another coroutine is loading; wait
        import time
        for _ in range(60):
            time.sleep(1)
            if _compressor is not None or _model_failed:
                break
        return _compressor

    _model_loading = True
    try:
        from llmlingua import PromptCompressor
        from config import settings
        logger.info(f"Loading LLMLingua-2 model: {settings.llmlingua_model}")
        _compressor = PromptCompressor(
            model_name=settings.llmlingua_model,
            use_llmlingua2=True,
            device_map=settings.llmlingua_device,
        )
        logger.info("LLMLingua-2 model loaded successfully")
    except Exception as e:
        logger.error(f"Failed to load LLMLingua-2 model: {e}")
        _model_failed = True
        _model_failed_at = time.monotonic()
    finally:
        _model_loading = False

    return _compressor


def compress_text(
    text: str,
    target_token: int = 300,
    rate: Optional[float] = None,
    force_tokens: Optional[list] = None,
) -> dict:
    """
    Compress text using LLMLingua-2.

    Args:
        text: Input text to compress
        target_token: Target token count (used if rate is None)
        rate: Compression rate 0.0-1.0 (fraction to KEEP; e.g. 0.5 = keep 50%)
        force_tokens: Tokens to always preserve

    Returns:
        dict with compressed_prompt, tokens_original, tokens_compressed,
              compression_ratio, savings_percent, method
    """
    tokens_original = count_tokens(text)
    t0 = time.monotonic()

    compressor = _load_model()

    if compressor is None:
        # Fallback: PASS-THROUGH. Truncation held the token budget by silently
        # discarding trailing content -- a broken contract. Returning the input
        # unchanged costs the caller tokens but never meaning; callers can read
        # `method` and decide.
        logger.warning("LLMLingua-2 unavailable, passing text through unchanged")
        compressed = text
        tokens_compressed = tokens_original
        method = "passthrough_fallback"
    else:
        try:
            if rate is not None:
                # Use rate-based compression
                result = compressor.compress_prompt(
                    text,
                    rate=rate,
                    force_tokens=force_tokens or [],
                )
            else:
                # Use target-token compression
                result = compressor.compress_prompt(
                    text,
                    target_token=target_token,
                    force_tokens=force_tokens or [],
                )
            compressed = result["compressed_prompt"]
            tokens_compressed = count_tokens(compressed)
            method = "llmlingua2"
        except Exception as e:
            logger.error(f"LLMLingua-2 compression error: {e}")
            compressed = _fallback_compress(text, target_token)
            tokens_compressed = count_tokens(compressed)
            method = "fallback_truncation"

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    tokens_saved = max(0, tokens_original - tokens_compressed)
    ratio = round(tokens_original / max(1, tokens_compressed), 2)
    savings_pct = round(tokens_saved / max(1, tokens_original) * 100, 1)

    return {
        "compressed_prompt": compressed,
        "tokens_original": tokens_original,
        "tokens_compressed": tokens_compressed,
        "tokens_saved": tokens_saved,
        "compression_ratio": ratio,
        "savings_percent": savings_pct,
        "processing_time_ms": elapsed_ms,
        "method": method,
    }


def _fallback_compress(text: str, target_token: int) -> str:
    """Simple sentence-boundary truncation fallback."""
    enc = _get_encoder()
    sentences = text.replace(". ", ".\n").split("\n")
    result = []
    total = 0
    for sent in sentences:
        t = len(enc.encode(sent))
        if total + t > target_token:
            break
        result.append(sent)
        total += t
    return " ".join(result) if result else text[:target_token * 4]


def get_model_status() -> dict:
    """Return current model loading status."""
    global _compressor, _model_failed
    if _compressor is not None:
        return {"status": "ready", "model": "llmlingua-2"}
    if _model_failed:
        return {"status": "failed", "model": "fallback"}
    return {"status": "not_loaded", "model": None}
