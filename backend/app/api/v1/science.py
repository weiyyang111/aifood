"""Kitchen science article listing, 7-section detail, and RAG Q&A (approved-only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ERR_NOT_FOUND, AppException
from app.core.security import get_current_user
from app.middlewares.content_safety import check_content_safety
from app.middlewares.quota import assert_quota_available, record_quota_usage
from app.models.knowledge import Ingredient, Recipe, ScienceArticle
from app.models.user import User
from app.schemas.common import ok
from app.schemas.science import ScienceAskRequest
from app.services.ai_orchestrator.client import ai_client
from app.services.ai_orchestrator.prompts import build_rag_qa_messages
from app.services.rag.hybrid_search import search_knowledge

router = APIRouter(prefix="/science", tags=["Kitchen Science"])


@router.get("/articles")
async def list_science_articles(
    request: Request,
    library_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List approved kitchen science articles (draft/food-safety pending items are strictly hidden)."""
    base_filters = [ScienceArticle.review_status == "approved"]
    if library_type:
        base_filters.append(ScienceArticle.library_type == library_type)

    total = int((await db.scalar(select(func.count(ScienceArticle.id)).where(*base_filters))) or 0)
    stmt = (
        select(ScienceArticle)
        .where(*base_filters)
        .order_by(ScienceArticle.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list((await db.scalars(stmt)).all())

    return ok(
        request,
        {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": a.id,
                    "title": a.title,
                    "library_type": a.library_type,
                    "one_line_conclusion": a.one_line_conclusion,
                    "safety_level": a.safety_level,
                    "review_status": a.review_status,
                    "reviewed_by": a.reviewed_by,
                    "view_count": int(a.view_count),
                }
                for a in rows
            ],
        },
    )


@router.get("/articles/{article_id}")
async def get_science_article_detail(
    article_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return 7-section kitchen science article (404 if draft/unapproved)."""
    article = await db.scalar(
        select(ScienceArticle).where(
            ScienceArticle.id == article_id,
            ScienceArticle.review_status == "approved",
        )
    )
    if article is None:
        raise AppException(ERR_NOT_FOUND, "未找到已发布的科普文章", http_status=404)

    article.view_count = int(article.view_count or 0) + 1
    await db.commit()
    await db.refresh(article)

    rel_ings: list[dict] = []
    if article.related_ingredient_ids:
        ings = list(
            (await db.scalars(select(Ingredient).where(Ingredient.id.in_(article.related_ingredient_ids)))).all()
        )
        rel_ings = [{"id": i.id, "name": i.name} for i in ings]

    rel_recipes: list[dict] = []
    if article.related_recipe_ids:
        recs = list(
            (
                await db.scalars(
                    select(Recipe).where(
                        Recipe.id.in_(article.related_recipe_ids),
                        Recipe.review_status == "approved",
                    )
                )
            ).all()
        )
        rel_recipes = [{"recipe_id": r.id, "title": r.title, "cook_time_min": int(r.cook_time_min)} for r in recs]

    return ok(
        request,
        {
            "id": article.id,
            "title": article.title,
            "library_type": article.library_type,
            "one_line_conclusion": article.one_line_conclusion,
            "comparison_media": list(article.comparison_media or []),
            "scientific_principle": article.scientific_principle,
            "correct_method": article.correct_method,
            "exceptions_and_limits": article.exceptions_and_limits,
            "related_ingredients": rel_ings,
            "related_recipes": rel_recipes,
            "source_reference": article.source_reference,
            "safety_level": article.safety_level,
            "review_status": article.review_status,
            "reviewed_by": article.reviewed_by,
            "reviewed_at": article.reviewed_at,
            "view_count": int(article.view_count),
        },
    )


@router.post("/articles/{article_id}/ask")
async def ask_science_article(
    article_id: int,
    req: ScienceAskRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Follow-up RAG Q&A grounded in an approved kitchen science article."""
    await check_content_safety(req.question, current_user.wx_openid)

    article = await db.scalar(
        select(ScienceArticle).where(
            ScienceArticle.id == article_id,
            ScienceArticle.review_status == "approved",
        )
    )
    if article is None:
        raise AppException(ERR_NOT_FOUND, "未找到已发布的科普文章", http_status=404)

    await assert_quota_available(db, current_user, "rag_ask")
    citations = await search_knowledge(db, f"{article.title} {req.question}", top_k=4)
    evidence = [
        {
            "source_type": "science_article",
            "source_id": article.id,
            "title": article.title,
            "snippet": f"结论：{article.one_line_conclusion}\n原理：{article.scientific_principle}\n做法：{article.correct_method}",
        },
        *citations,
    ]

    messages = build_rag_qa_messages(req.question, evidence)
    llm_payload, usage, llm_degraded = await ai_client.chat_json(messages)

    if not llm_degraded and llm_payload and llm_payload.get("answer_markdown"):
        await record_quota_usage(
            db,
            current_user.id,
            "rag_ask",
            tokens_input=usage["tokens_input"],
            tokens_output=usage["tokens_output"],
            estimated_cost_fen=usage["estimated_cost_fen"],
            is_degraded=False,
        )
        await db.commit()
        return ok(
            request,
            {
                "source": "rag_llm",
                "quota_deducted": True,
                "answer_markdown": str(llm_payload["answer_markdown"]),
                "citations": citations,
            },
        )

    await record_quota_usage(db, current_user.id, "rag_ask", is_degraded=True)
    await db.commit()
    fallback_md = (
        f"**核心结论**：{article.one_line_conclusion}\n\n"
        f"**正确实操**：{article.correct_method}\n\n"
        f"**适用边界**：{article.exceptions_and_limits or '按日常家庭烹饪温度与时间操作即可。'}"
    )
    return ok(
        request,
        {
            "source": "rag_fallback",
            "quota_deducted": False,
            "answer_markdown": fallback_md,
            "citations": citations,
        },
    )
