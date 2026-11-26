"""
Cost guard (tiêu chí 8) — Theo dõi ngân sách LLM trong Redis.
"""
import logging
import time

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_key() -> str:
    return f"cost_guard:daily:{time.strftime('%Y-%m-%d')}"


def _monthly_key() -> str:
    return f"cost_guard:monthly:{time.strftime('%Y-%m')}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget -> raise HTTPException(status_code=402)."""
    if r is None:
        return

    try:
        daily_spent = float(r.get(_daily_key()) or 0.0)
        monthly_spent = float(r.get(_monthly_key()) or 0.0)
    except Exception as exc:
        logger.warning(f"Redis cost guard unavailable: {exc}")
        return

    if daily_spent >= settings.daily_budget_usd:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "Daily budget exceeded",
                "spent_usd": round(daily_spent, 6),
                "budget_usd": settings.daily_budget_usd,
            },
        )

    if monthly_spent >= settings.monthly_budget_usd:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "Monthly budget exceeded",
                "spent_usd": round(monthly_spent, 6),
                "budget_usd": settings.monthly_budget_usd,
            },
        )


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng trong Redis."""
    cost = (
        (input_tokens / 1000.0) * PRICE_INPUT_PER_1K
        + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    )
    if r is None:
        return cost

    try:
        daily_k = _daily_key()
        monthly_k = _monthly_key()
        pipe = r.pipeline()
        pipe.incrbyfloat(daily_k, cost)
        pipe.expire(daily_k, 2 * 86400)
        pipe.incrbyfloat(monthly_k, cost)
        pipe.expire(monthly_k, 32 * 86400)
        pipe.execute()
    except Exception as exc:
        logger.warning(f"Redis cost guard record failed: {exc}")

    return cost
