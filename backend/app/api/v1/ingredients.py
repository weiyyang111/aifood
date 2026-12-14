"""Ingredient search suggestion (alias/pinyin normalization) and 10-dimension detail."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ERR_NOT_FOUND, AppException
from app.models.knowledge import (
    Ingredient,
    IngredientPairing,
    IngredientSubstitution,
    KnowledgeChunk,
    Recipe,
    RecipeIngredient,
)
from app.schemas.common import ok

router = APIRouter(prefix="/ingredients", tags=["Ingredients"])


def _to_suggest_item(ing: Ingredient) -> dict:
    return {
        "id": ing.id,
        "name": ing.name,
        "aliases": list(ing.aliases or []),
        "pinyin_abbr": ing.pinyin_abbr,
        "category": ing.category,
        "is_common_pantry": ing.is_common_pantry,
        "is_quick_pill": ing.is_quick_pill,
        "allergen_tag": ing.allergen_tag,
    }


@router.get("/suggest")
async def suggest_ingredients(
    request: Request,
    q: str = Query(default="", max_length=64),
    category: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Fuzzy match ingredients by canonical name, alias (e.g. 洋芋->土豆), or pinyin abbr."""
    stmt = select(Ingredient).where(Ingredient.review_status == "approved")
    if category:
        stmt = stmt.where(Ingredient.category == category)
    all_ingredients = list((await db.scalars(stmt.order_by(Ingredient.id))).all())

    quick_pills = [_to_suggest_item(ing) for ing in all_ingredients if ing.is_quick_pill][:16]

    keyword = q.strip().lower()
    if not keyword:
        items = [_to_suggest_item(ing) for ing in all_ingredients[:limit]]
        return ok(request, {"items": items, "quick_pills": quick_pills})

    exact_matches: list[Ingredient] = []
    alias_or_partial: list[Ingredient] = []

    for ing in all_ingredients:
        name_l = ing.name.lower()
        aliases_l = [a.lower() for a in (ing.aliases or [])]
        pinyin_l = (ing.pinyin_abbr or "").lower()

        if name_l == keyword or keyword in aliases_l or pinyin_l == keyword:
            exact_matches.append(ing)
        elif (
            keyword in name_l
            or any(keyword in a for a in aliases_l)
            or (pinyin_l and pinyin_l.startswith(keyword))
        ):
            alias_or_partial.append(ing)

    merged = (exact_matches + alias_or_partial)[:limit]
    return ok(
        request,
        {
            "items": [_to_suggest_item(ing) for ing in merged],
            "quick_pills": quick_pills,
        },
    )


@router.get("/{ingredient_id}")
async def get_ingredient_detail(
    ingredient_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return 10-dimension structured profile, top pairings, substitutions, and related recipes."""
    ing = await db.scalar(select(Ingredient).where(Ingredient.id == ingredient_id))
    if ing is None or ing.review_status != "approved":
        raise AppException(ERR_NOT_FOUND, "未找到该食材档案", http_status=404)

    # Top pairings where ingredient appears on either side A or B
    pair_stmt = (
        select(IngredientPairing)
        .where(
            IngredientPairing.review_status == "approved",
            or_(
                IngredientPairing.ingredient_a_id == ingredient_id,
                IngredientPairing.ingredient_b_id == ingredient_id,
            ),
        )
        .order_by(IngredientPairing.pairing_score.desc())
        .limit(12)
    )
    pairings = list((await db.scalars(pair_stmt)).all())
    partner_ids = {
        p.ingredient_b_id if p.ingredient_a_id == ingredient_id else p.ingredient_a_id
        for p in pairings
    }
    partner_map: dict[int, Ingredient] = {}
    if partner_ids:
        partners = list((await db.scalars(select(Ingredient).where(Ingredient.id.in_(partner_ids)))).all())
        partner_map = {p.id: p for p in partners}

    top_pairings: list[dict] = []
    for p in pairings:
        pid = p.ingredient_b_id if p.ingredient_a_id == ingredient_id else p.ingredient_a_id
        partner = partner_map.get(pid)
        if partner:
            top_pairings.append(
                {
                    "ingredient_id": partner.id,
                    "name": partner.name,
                    "pairing_score": p.pairing_score,
                    "synergy_type": p.synergy_type,
                    "reason_summary": p.reason_summary,
                    "science_basis": p.science_basis,
                }
            )

    # Substitutions
    sub_stmt = select(IngredientSubstitution).where(
        IngredientSubstitution.review_status == "approved",
        IngredientSubstitution.original_ingredient_id == ingredient_id,
    )
    subs = list((await db.scalars(sub_stmt)).all())
    sub_ids = {s.substitute_ingredient_id for s in subs if s.substitute_ingredient_id is not None}
    sub_name_map: dict[int, str] = {}
    if sub_ids:
        sub_ings = list((await db.scalars(select(Ingredient).where(Ingredient.id.in_(sub_ids)))).all())
        sub_name_map = {si.id: si.name for si in sub_ings}

    substitutions = [
        {
            "name": (
                sub_name_map.get(s.substitute_ingredient_id)
                if s.substitute_ingredient_id is not None
                else None
            )
            or s.substitute_name_fallback
            or "同类型食材",
            "applicable_context": s.applicable_context,
            "ratio_hint": s.ratio_hint,
            "flavor_impact": s.flavor_impact,
        }
        for s in subs
    ]

    # Related approved recipes
    rel_stmt = (
        select(Recipe)
        .join(RecipeIngredient, RecipeIngredient.recipe_id == Recipe.id)
        .where(
            RecipeIngredient.ingredient_id == ingredient_id,
            Recipe.review_status == "approved",
        )
        .distinct()
        .order_by(Recipe.total_time_min.asc())
        .limit(10)
    )
    related_recipes = [
        {
            "recipe_id": r.id,
            "title": r.title,
            "dish_role": r.dish_role,
            "cook_time_min": int(r.cook_time_min),
        }
        for r in (await db.scalars(rel_stmt)).all()
    ]

    # Approved CN supplement knowledge highlights for this ingredient
    cn_stmt = (
        select(KnowledgeChunk)
        .where(
            KnowledgeChunk.review_status == "approved",
            or_(
                (KnowledgeChunk.source_type == "ingredient") & (KnowledgeChunk.source_id == ingredient_id),
                (KnowledgeChunk.source_type == "food_safety") & (KnowledgeChunk.source_id == (100000 + ingredient_id)),
            ),
        )
        .order_by(KnowledgeChunk.id.asc())
    )
    cn_chunks = [
        kc
        for kc in (await db.scalars(cn_stmt)).all()
        if (kc.metadata_json or {}).get("origin") == "cn_supplement"
    ]
    cn_chunks.sort(key=lambda kc: (0 if kc.source_type == "food_safety" else 1, kc.id))
    knowledge_highlights = []
    for kc in cn_chunks[:6]:
        meta = kc.metadata_json or {}
        clean_title = kc.title
        prefix = f"{ing.name} · "
        if clean_title.startswith(prefix):
            clean_title = clean_title[len(prefix) :]
        first_line = str(kc.chunk_text or "").splitlines()[0].strip()
        knowledge_highlights.append(
            {
                "title": clean_title,
                "snippet": first_line[:220],
                "item_type": meta.get("item_type"),
                "temperature": meta.get("temperature"),
                "duration": meta.get("duration"),
                "source_type": kc.source_type,
            }
        )

    return ok(
        request,
        {
            "id": ing.id,
            "name": ing.name,
            "aliases": list(ing.aliases or []),
            "category": ing.category,
            "allergen_tag": ing.allergen_tag,
            "avg_price_per_500g": float(ing.avg_price_per_500g) if ing.avg_price_per_500g is not None else None,
            "review_status": ing.review_status,
            "profile": {
                "characteristics": ing.characteristics,
                "selection_tips": ing.selection_tips,
                "storage_guide": ing.storage_guide or {},
                "prep_guide": ing.prep_guide,
                "cooking_science": ing.cooking_science,
                "common_pitfalls": ing.common_pitfalls,
                "safety_notes": ing.safety_notes,
            },
            "recommended_methods": list(ing.recommended_methods or []),
            "top_pairings": top_pairings,
            "substitutions": substitutions,
            "related_recipes": related_recipes,
            "evidence_sources": list(ing.evidence_sources or []),
            "knowledge_highlights": knowledge_highlights,
        },
    )
