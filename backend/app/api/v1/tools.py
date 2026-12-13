"""Culinary utility toolbox routes (seasoning formulas & ingredient substitutions)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.knowledge import Ingredient, IngredientSubstitution, SeasoningFormula
from app.schemas.common import ok

router = APIRouter(prefix="/tools", tags=["Kitchen Toolbox"])


@router.get("/formulas")
async def list_seasoning_formulas(
    request: Request,
    category: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return approved sauce, marinade, and steamed-egg formulas."""
    stmt = select(SeasoningFormula).where(SeasoningFormula.review_status == "approved")
    if category:
        stmt = stmt.where(SeasoningFormula.category == category)
    rows = list((await db.scalars(stmt.order_by(SeasoningFormula.id.asc()))).all())

    return ok(
        request,
        {
            "items": [
                {
                    "id": f.id,
                    "formula_code": f.formula_code,
                    "title": f.title,
                    "category": f.category,
                    "base_weight_g": int(f.base_weight_g),
                    "items_json": list(f.items_json or []),
                    "usage_tips": f.usage_tips,
                }
                for f in rows
            ]
        },
    )


@router.get("/substitutions")
async def search_substitutions(
    request: Request,
    ingredient_id: int | None = Query(default=None),
    q: str = Query(default="", max_length=64),
    context: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Search ingredient substitution rules by ingredient_id or keyword (supports aliases)."""
    all_ings = list((await db.scalars(select(Ingredient))).all())
    ing_by_id = {ing.id: ing for ing in all_ings}

    matched_orig_ids: set[int] | None = None
    if ingredient_id is not None:
        matched_orig_ids = {ingredient_id}
    elif q.strip():
        kw = q.strip().lower()
        matched_orig_ids = {
            ing.id
            for ing in all_ings
            if kw in ing.name.lower()
            or any(kw in a.lower() for a in (ing.aliases or []))
            or (ing.pinyin_abbr and ing.pinyin_abbr.lower().startswith(kw))
        }
        if not matched_orig_ids:
            return ok(request, {"items": []})

    stmt = select(IngredientSubstitution).where(IngredientSubstitution.review_status == "approved")
    if matched_orig_ids is not None:
        stmt = stmt.where(IngredientSubstitution.original_ingredient_id.in_(matched_orig_ids))
    if context:
        stmt = stmt.where(IngredientSubstitution.applicable_context.contains(context))

    subs = list((await db.scalars(stmt.order_by(IngredientSubstitution.id.asc()))).all())
    items = []
    for s in subs:
        orig_ing = ing_by_id.get(s.original_ingredient_id)
        sub_ing = ing_by_id.get(s.substitute_ingredient_id) if s.substitute_ingredient_id else None
        items.append(
            {
                "id": s.id,
                "original_ingredient_id": s.original_ingredient_id,
                "original_name": orig_ing.name if orig_ing else str(s.original_ingredient_id),
                "substitute_ingredient_id": s.substitute_ingredient_id,
                "substitute_name": (sub_ing.name if sub_ing else None) or s.substitute_name_fallback or "同类型食材",
                "applicable_context": s.applicable_context,
                "ratio_hint": s.ratio_hint,
                "flavor_impact": s.flavor_impact,
            }
        )

    return ok(request, {"items": items})
