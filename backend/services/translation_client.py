"""
TokensTransfer — Integration client for TokenTranslation service (co-located service)
Calls the sibling tokentranslation API for additional token savings via language optimization.
"""
import logging
from typing import Optional

import httpx

from config import settings

logger = logging.getLogger("tokenstransfer.translation_client")

_CLIENT_TIMEOUT = 30.0


async def translate_for_savings(
    text: str,
    api_key: str,
    use_tokinensis: bool = False,
    tokinensis_version: int = 2,
) -> dict:
    """
    Call the TokenTranslation service to further reduce tokens via language optimization.

    Args:
        text: Text to translate (already compressed by LLMLingua-2)
        api_key: User's API key for TokenTranslation service
        use_tokinensis: Whether to apply Tokinensis encoding
        tokinensis_version: 1 or 2

    Returns:
        dict with optimized_text, tokens_original, tokens_final, tokens_saved,
              savings_percent, backend_used, tokinensis_applied
    """
    url = f"{settings.translation_api_url}/translate/in"
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    payload = {
        "text": text,
        "use_tokinensis": use_tokinensis,
        "tokinensis_version": tokinensis_version,
    }

    try:
        async with httpx.AsyncClient(timeout=_CLIENT_TIMEOUT) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as e:
        logger.warning(f"TokenTranslation API error {e.response.status_code}: {e.response.text}")
        return None
    except Exception as e:
        logger.error(f"TokenTranslation connection failed: {e}")
        return None


async def translate_back(
    text: str,
    target_lang: str,
    api_key: str,
    was_tokinensis: bool = False,
    tokinensis_version: int = 2,
) -> Optional[str]:
    """Translate LLM response back to original language."""
    url = f"{settings.translation_api_url}/translate/out"
    headers = {"X-API-Key": api_key}
    payload = {
        "text": text,
        "target_lang": target_lang,
        "was_tokinensis": was_tokinensis,
        "tokinensis_version": tokinensis_version,
    }
    try:
        async with httpx.AsyncClient(timeout=_CLIENT_TIMEOUT) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json().get("text", text)
    except Exception as e:
        logger.error(f"Translate-out failed: {e}")
        return text


async def check_translation_service() -> dict:
    """Health check for TokenTranslation service."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.translation_api_url}/health")
            if resp.status_code == 200:
                return {"status": "ok", "url": settings.translation_api_url}
    except Exception:
        pass
    return {"status": "unavailable", "url": settings.translation_api_url}
