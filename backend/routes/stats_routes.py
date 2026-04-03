"""
TokensTransfer — Stats routes
GET /stats       → user stats
GET /stats/global → public global platform stats
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from auth import get_current_user
from database import User, CompressionLog, get_db

router = APIRouter(prefix="/stats", tags=["Stats"])


@router.get("")
async def user_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Recent 10 logs
    result = await db.execute(
        select(CompressionLog)
        .where(CompressionLog.user_id == current_user.id)
        .order_by(CompressionLog.created_at.desc())
        .limit(10)
    )
    logs = result.scalars().all()

    return {
        "user": {
            "username": current_user.username,
            "plan": current_user.plan,
            "total_requests": current_user.total_requests,
            "tokens_original": current_user.total_tokens_original,
            "tokens_saved": current_user.total_tokens_saved,
            "savings_percent": round(
                current_user.total_tokens_saved / max(1, current_user.total_tokens_original) * 100, 1
            ),
            "member_since": current_user.created_at.isoformat(),
        },
        "recent_logs": [
            {
                "id": l.id,
                "tokens_original": l.tokens_original,
                "tokens_compressed": l.tokens_compressed,
                "tokens_saved": l.total_tokens_saved,
                "ratio": f"{l.compression_ratio}x",
                "pipeline": l.pipeline_used,
                "ms": l.processing_time_ms,
                "at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    }


@router.get("/global")
async def global_stats(db: AsyncSession = Depends(get_db)):
    """Public stats — no auth required."""
    r_users = await db.execute(select(func.count()).select_from(User).where(User.is_active == True))
    r_requests = await db.execute(select(func.sum(CompressionLog.total_tokens_saved)))
    r_total_requests = await db.execute(select(func.count()).select_from(CompressionLog))
    r_avg_ratio = await db.execute(select(func.avg(CompressionLog.compression_ratio)))

    total_users = r_users.scalar() or 0
    total_tokens_saved = r_requests.scalar() or 0
    total_requests = r_total_requests.scalar() or 0
    avg_ratio = round(r_avg_ratio.scalar() or 1.0, 2)

    # Estimate cost savings (GPT-4: ~$0.03/1K tokens input)
    cost_saved_usd = round(total_tokens_saved / 1000 * 0.03, 2)

    return {
        "users": total_users,
        "total_compressions": total_requests,
        "total_tokens_saved": total_tokens_saved,
        "avg_compression_ratio": f"{avg_ratio}x",
        "estimated_cost_saved_usd": cost_saved_usd,
    }
