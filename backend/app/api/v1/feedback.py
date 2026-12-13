"""Favorites, post-cooking feedback loop, and funnel analytics routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, get_optional_user
from app.middlewares.content_safety import check_content_safety
from app.models.business import AnalyticsEvent, CookingFeedback, UserFavorite
from app.models.knowledge import Recipe, ScienceArticle
from app.models.user import User
from app.schemas.common import ok
from app.schemas.feedback import (
    AnalyticsBatchRequest,
    FavoriteCreateRequest,
    FavoriteDeleteRequest,
    FeedbackCreateRequest,
)

router = APIRouter(tags=["Favorites, Feedback & Analytics"])


@router.get("/favorites")
async def list_favorites(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List user favorites with resolved recipe/article titles."""
    rows = list(
        (
            await db.scalars(
                select(UserFavorite)
                .where(UserFavorite.user_id == current_user.id)
                .order_by(UserFavorite.created_at.desc())
            )
        ).all()
    )

    recipe_ids = [r.target_id for r in rows if r.target_type == "recipe"]
    article_ids = [r.target_id for r in rows if r.target_type == "science_article"]

    recipe_titles: dict[int, str] = {}
    if recipe_ids:
        recs = list((await db.scalars(select(Recipe).where(Recipe.id.in_(recipe_ids)))).all())
        recipe_titles = {r.id: r.title for r in recs}

    article_titles: dict[int, str] = {}
    if article_ids:
        arts = list((await db.scalars(select(ScienceArticle).where(ScienceArticle.id.in_(article_ids)))).all())
        article_titles = {a.id: a.title for a in arts}

    items = []
    for fav in rows:
        title = None
        if fav.target_type == "recipe":
            title = recipe_titles.get(fav.target_id)
        elif fav.target_type == "science_article":
            title = article_titles.get(fav.target_id)
        elif fav.target_type == "meal_plan":
            title = f"推荐餐单 #{fav.target_id}"
        items.append(
            {
                "id": fav.id,
                "target_type": fav.target_type,
                "target_id": fav.target_id,
                "title": title,
                "created_at": fav.created_at,
            }
        )
    return ok(request, {"items": items})


@router.post("/favorites")
async def add_favorite(
    req: FavoriteCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Idempotently save a favorite recipe, science article, or meal plan."""
    existing = await db.scalar(
        select(UserFavorite).where(
            UserFavorite.user_id == current_user.id,
            UserFavorite.target_type == req.target_type,
            UserFavorite.target_id == req.target_id,
        )
    )
    if existing is None:
        existing = UserFavorite(
            user_id=current_user.id,
            target_type=req.target_type,
            target_id=req.target_id,
        )
        db.add(existing)
        await db.commit()
        await db.refresh(existing)

    return ok(
        request,
        {
            "id": existing.id,
            "target_type": existing.target_type,
            "target_id": existing.target_id,
            "favorited": True,
        },
    )


@router.delete("/favorites")
async def remove_favorite(
    req: FavoriteDeleteRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Remove an existing favorite entry."""
    existing = await db.scalar(
        select(UserFavorite).where(
            UserFavorite.user_id == current_user.id,
            UserFavorite.target_type == req.target_type,
            UserFavorite.target_id == req.target_id,
        )
    )
    if existing is not None:
        await db.delete(existing)
        await db.commit()

    return ok(
        request,
        {
            "target_type": req.target_type,
            "target_id": req.target_id,
            "favorited": False,
        },
    )


@router.get("/feedbacks")
async def list_feedbacks(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List current user's cooking history feedbacks."""
    rows = list(
        (
            await db.scalars(
                select(CookingFeedback)
                .where(CookingFeedback.user_id == current_user.id)
                .order_by(CookingFeedback.created_at.desc())
                .limit(50)
            )
        ).all()
    )
    return ok(
        request,
        {
            "items": [
                {
                    "id": fb.id,
                    "meal_plan_id": fb.meal_plan_id,
                    "recipe_id": fb.recipe_id,
                    "rating_tag": fb.rating_tag,
                    "actual_minutes": fb.actual_minutes,
                    "note": fb.note,
                    "created_at": fb.created_at,
                }
                for fb in rows
            ]
        },
    )


@router.post("/feedbacks")
async def create_feedback(
    req: FeedbackCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Submit post-cooking feedback (runs content safety check on free-text notes)."""
    await check_content_safety(req.note, current_user.wx_openid)

    fb = CookingFeedback(
        user_id=current_user.id,
        meal_plan_id=req.meal_plan_id,
        recipe_id=req.recipe_id,
        rating_tag=req.rating_tag,
        actual_minutes=req.actual_minutes,
        note=req.note,
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)

    return ok(
        request,
        {
            "id": fb.id,
            "meal_plan_id": fb.meal_plan_id,
            "recipe_id": fb.recipe_id,
            "rating_tag": fb.rating_tag,
            "actual_minutes": fb.actual_minutes,
            "note": fb.note,
            "created_at": fb.created_at,
        },
    )


@router.post("/analytics/events")
async def ingest_analytics_events(
    req: AnalyticsBatchRequest,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Batch ingest funnel and AI-layer telemetry events."""
    uid = current_user.id if current_user is not None else None
    for ev in req.events:
        db.add(
            AnalyticsEvent(
                user_id=uid,
                session_id=ev.session_id,
                event_name=ev.event_name,
                event_props=ev.event_props,
            )
        )
    await db.commit()
    return ok(request, {"accepted": len(req.events)})
