"""Membership tier quota enforcement and usage logging."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ERR_QUOTA_EXCEEDED, AppException
from app.models.user import User, UserQuotaLog

QUOTA_LIMITS: dict[str, dict[str, int | None]] = {
    "free": {
        "ai_meal_recommend": 3,
        "cooking_schedule": 3,
        "rag_ask": 5,
    },
    "pro": {
        "ai_meal_recommend": 30,
        "cooking_schedule": None,
        "rag_ask": 50,
    },
    "family": {
        "ai_meal_recommend": 60,
        "cooking_schedule": None,
        "rag_ask": 100,
    },
}


async def _count_today_usage(db: AsyncSession, user_id: int, quota_type: str) -> int:
    stmt = select(func.count(UserQuotaLog.id)).where(
        UserQuotaLog.user_id == user_id,
        UserQuotaLog.quota_type == quota_type,
        UserQuotaLog.used_date == date.today(),
        UserQuotaLog.is_degraded.is_(False),
    )
    count = await db.scalar(stmt)
    return int(count or 0)


async def get_daily_quota_remaining(db: AsyncSession, user: User) -> dict[str, int | None]:
    """Return remaining daily quota for all MVP metered features."""
    tier_limits = QUOTA_LIMITS.get(user.membership_tier, QUOTA_LIMITS["free"])
    result: dict[str, int | None] = {}
    for qtype, limit in tier_limits.items():
        if limit is None:
            result[qtype] = None
        else:
            used = await _count_today_usage(db, user.id, qtype)
            result[qtype] = max(0, limit - used)
    return result


async def assert_quota_available(db: AsyncSession, user: User, quota_type: str) -> int | None:
    """Ensure user has remaining daily quota; raise 42901 if exhausted."""
    tier_limits = QUOTA_LIMITS.get(user.membership_tier, QUOTA_LIMITS["free"])
    limit = tier_limits.get(quota_type)
    if limit is None:
        return None
    used = await _count_today_usage(db, user.id, quota_type)
    remaining = max(0, limit - used)
    if remaining <= 0:
        raise AppException(
            ERR_QUOTA_EXCEEDED,
            "今日 AI 智能次数已用完（明日 0 点恢复），可切换使用基础规则推荐",
            http_status=429,
            data={"quota_type": quota_type, "quota_remaining": 0},
        )
    return remaining


async def record_quota_usage(
    db: AsyncSession,
    user_id: int,
    quota_type: str,
    *,
    tokens_input: int = 0,
    tokens_output: int = 0,
    estimated_cost_fen: float = 0.0,
    is_degraded: bool = False,
) -> None:
    """Append a quota log row. Degraded runs are logged with `is_degraded=True` and never deducted."""
    log = UserQuotaLog(
        user_id=user_id,
        quota_type=quota_type,
        used_date=date.today(),
        tokens_input=tokens_input,
        tokens_output=tokens_output,
        estimated_cost_fen=Decimal(str(round(estimated_cost_fen, 4))),
        is_degraded=is_degraded,
    )
    db.add(log)
    await db.flush()
