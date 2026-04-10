"""
Vision routing for triple-scan analysis.

Chat routing has been removed — the LangChain agent in services/lc_agent.py
handles all chat via run_chat_agent(). This file now only routes the
face-scan triple-image analysis to the appropriate vision provider.

llm_analyze_triple_full() is used by api/scans.py.
"""

import logging
from typing import Any, Dict

from services.llm_provider import use_openai

logger = logging.getLogger(__name__)


async def _call_openai_triple(front: bytes, left: bytes, right: bytes, onboarding_json: str):
    from services.openai_service import openai_service

    return await openai_service.analyze_triple_full(front, left, right, onboarding_json)


async def _call_gemini_triple(front: bytes, left: bytes, right: bytes, onboarding_json: str):
    from services.gemini_service import gemini_service

    return await gemini_service.analyze_triple_full(front, left, right, onboarding_json)


async def llm_analyze_triple_full(
    front: bytes,
    left: bytes,
    right: bytes,
    onboarding_json: str = "{}",
) -> Dict[str, Any]:
    primary_is_openai = use_openai()
    primary = _call_openai_triple if primary_is_openai else _call_gemini_triple
    fallback = _call_gemini_triple if primary_is_openai else _call_openai_triple
    primary_name = "openai" if primary_is_openai else "gemini"
    fallback_name = "gemini" if primary_is_openai else "openai"

    try:
        return await primary(front, left, right, onboarding_json)
    except Exception as primary_err:
        logger.warning(
            "Vision primary provider %s failed (%s: %s); trying %s",
            primary_name,
            type(primary_err).__name__,
            primary_err,
            fallback_name,
        )
        try:
            return await fallback(front, left, right, onboarding_json)
        except Exception as fallback_err:
            logger.exception(
                "Vision fallback provider %s also failed: %s", fallback_name, fallback_err
            )
            raise primary_err
