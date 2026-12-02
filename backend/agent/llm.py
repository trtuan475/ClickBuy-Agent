"""Lớp LLM: mọi nhà cung cấp có endpoint tương thích OpenAI (Gemini, OpenAI, OpenRouter...).

Đổi model chỉ cần sửa .env: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY, LLM_FALLBACK_MODELS.

Model dự phòng: model mới hay bị quá tải (503 "high demand") hoặc treo. `stream_complete()` thử lần lượt
[model chính, *dự phòng]. Model vừa lỗi bị tạm bỏ qua COOLDOWN giây (circuit breaker) để
các câu hỏi sau không phải chờ timeout lại từ đầu.
"""
from __future__ import annotations

import logging
import time

import openai
from openai import OpenAI

from app.config import settings

log = logging.getLogger(__name__)

# Lỗi tạm thời phía nhà cung cấp -> chuyển model. Lỗi khác (key sai, tham số sai) -> báo ngay.
RETRYABLE = (openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError,
             openai.RateLimitError)
COOLDOWN = 300  # giây


class LLMUnavailableError(RuntimeError):
    """Mọi model đều lỗi tạm thời (mất kết nối, quá tải, hết hạn mức)."""


_failed_at: dict[str, float] = {}


def make_client() -> OpenAI:
    if not settings.llm_api_key:
        raise RuntimeError("Thiếu LLM_API_KEY trong .env (key Gemini lấy ở Google AI Studio)")
    return OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                  timeout=settings.llm_timeout, max_retries=0)


def model_chain(primary: str | None = None) -> list[str]:
    models = [primary or settings.llm_model]
    models += [m.strip() for m in settings.llm_fallback_models.split(",") if m.strip()]
    return list(dict.fromkeys(models))  # bỏ trùng, giữ thứ tự


def _order(models: list[str], now: float) -> list[str]:
    """Model đang trong thời gian nghỉ xuống cuối (vẫn thử nếu mọi model khác cũng lỗi)."""
    cooling = lambda m: now - _failed_at.get(m, -COOLDOWN) < COOLDOWN
    return [m for m in models if not cooling(m)] + [m for m in models if cooling(m)]


def stream_complete(client, models: list[str], **kwargs):
    """Gọi chat.completions (stream=True) với model đầu tiên chạy được. Trả (iterator các chunk, model_đã_dùng).

    Chỉ chuyển model dự phòng khi lỗi xảy ra TRƯỚC chunk đầu tiên (lúc kết nối / chờ phản hồi):
    đã có chữ hiện ra cho người dùng thì không đổi model giữa chừng nữa.
    """
    last_err: Exception | None = None
    for model in _order(models, time.monotonic()):
        try:
            stream = iter(client.chat.completions.create(model=model, stream=True, **kwargs))
            first = next(stream, None)
            _failed_at.pop(model, None)
            return _chain(first, stream), model
        except RETRYABLE as e:
            log.warning("LLM %s lỗi tạm thời (%s), chuyển model dự phòng", model, type(e).__name__)
            _failed_at[model] = time.monotonic()
            last_err = e
    raise LLMUnavailableError(f"Tất cả model đều lỗi: {models}. Lỗi cuối: {last_err}") from last_err


def _chain(first, rest):
    if first is not None:
        yield first
    yield from rest
