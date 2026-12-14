"""Recipe detail (dynamic serving scaling) and 3-feature Q&A routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.exceptions import ERR_NOT_FOUND, ERR_VALIDATION, AppException
from app.core.security import get_current_user
from app.middlewares.content_safety import check_content_safety
from app.middlewares.quota import assert_quota_available, record_quota_usage
from app.models.knowledge import (
    Ingredient,
    IngredientPairing,
    IngredientSubstitution,
    Recipe,
    RecipeIngredient,
)
from app.models.user import User
from app.schemas.common import ok
from app.schemas.recipe import RecipeAskRequest
from app.services.ai_orchestrator.client import ai_client
from app.services.ai_orchestrator.prompts import build_rag_qa_messages
from app.services.rag.hybrid_search import search_knowledge

router = APIRouter(prefix="/recipes", tags=["Recipes"])


def _round_kitchen_amount(val: float, unit: str | None, role: str) -> float:
    if unit in {"个", "颗", "只", "根", "片", "瓣"}:
        # Round to nearest 0.5 for pieces/eggs, min 0.5
        return max(0.5, round(val * 2) / 2)
    if val >= 20 and role in {"main", "sub"}:
        # Nearest 5g/ml for large quantities
        return float(max(5, int(round(val / 5.0) * 5)))
    return round(val, 1)


def _format_scaled_amount(val: float | None, unit: str | None, fallback_text: str) -> str:
    if val is None or not unit:
        return fallback_text
    if abs(val - round(val)) < 1e-6:
        num_str = str(int(round(val)))
    else:
        num_str = f"{val:g}"
    return f"{num_str}{unit}"


@router.get("/{recipe_id}")
async def get_recipe_detail(
    recipe_id: int,
    request: Request,
    servings: int | None = Query(default=None, ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return full recipe details with optional linear/nonlinear serving scaling."""
    stmt = (
        select(Recipe)
        .where(Recipe.id == recipe_id, Recipe.review_status == "approved")
        .options(selectinload(Recipe.recipe_ingredients).selectinload(RecipeIngredient.ingredient))
    )
    recipe = await db.scalar(stmt)
    if recipe is None:
        raise AppException(ERR_NOT_FOUND, "未找到该菜谱", http_status=404)

    base_servings = max(1, int(recipe.base_servings))
    target_servings = servings or base_servings
    ratio = target_servings / base_servings

    scaled_ingredients: list[dict] = []
    for ri in recipe.recipe_ingredients:
        raw_val = float(ri.amount_value) if ri.amount_value is not None else None
        scaled_val = raw_val
        display_text = ri.amount_text

        if raw_val is not None and target_servings != base_servings:
            factor = ratio ** 0.85 if ri.role == "seasoning" else ratio
            scaled_val = _round_kitchen_amount(raw_val * factor, ri.amount_unit, ri.role)
            display_text = _format_scaled_amount(scaled_val, ri.amount_unit, ri.amount_text)

        scaled_ingredients.append(
            {
                "ingredient_id": ri.ingredient_id,
                "name": ri.ingredient.name if ri.ingredient else str(ri.ingredient_id),
                "role": ri.role,
                "amount_value": scaled_val,
                "amount_unit": ri.amount_unit,
                "amount_text": display_text,
                "is_optional": ri.is_optional,
            }
        )

    return ok(
        request,
        {
            "id": recipe.id,
            "title": recipe.title,
            "subtitle": recipe.subtitle,
            "cuisine_type": recipe.cuisine_type,
            "dish_role": recipe.dish_role,
            "base_servings": base_servings,
            "target_servings": target_servings,
            "prep_time_min": int(recipe.prep_time_min),
            "cook_time_min": int(recipe.cook_time_min),
            "total_time_min": int(recipe.total_time_min or (recipe.prep_time_min + recipe.cook_time_min)),
            "difficulty": int(recipe.difficulty),
            "estimated_cost_yuan": float(recipe.estimated_cost_yuan) if recipe.estimated_cost_yuan is not None else None,
            "spice_level": int(recipe.spice_level),
            "taste_tags": list(recipe.taste_tags or []),
            "scene_tags": list(recipe.scene_tags or []),
            "required_appliances": list(recipe.required_appliances or ["stove"]),
            "allergen_tags": list(recipe.allergen_tags or []),
            "ingredients": scaled_ingredients,
            "steps": list(recipe.steps_json or []),
            "seasoning_summary": recipe.seasoning_summary,
            "success_keys": list(recipe.success_keys or []),
            "pitfalls": list(recipe.pitfalls or []),
            "pairing_explanation": recipe.pairing_explanation,
            "cover_image_url": recipe.cover_image_url,
        },
    )


@router.post("/{recipe_id}/ask")
async def ask_recipe_question(
    recipe_id: int,
    req: RecipeAskRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Handle the 3 signature recipe buttons: why_pairing, missing_ingredient, how_better."""
    await check_content_safety(req.user_question, current_user.wx_openid)

    stmt = (
        select(Recipe)
        .where(Recipe.id == recipe_id, Recipe.review_status == "approved")
        .options(selectinload(Recipe.recipe_ingredients).selectinload(RecipeIngredient.ingredient))
    )
    recipe = await db.scalar(stmt)
    if recipe is None:
        raise AppException(ERR_NOT_FOUND, "未找到该菜谱", http_status=404)

    # 1. Why this pairing? -> DB hit first (zero quota cost)
    if req.action == "why_pairing":
        main_sub_ids = sorted(
            {ri.ingredient_id for ri in recipe.recipe_ingredients if ri.role in {"main", "sub"}}
        )
        pairings: list[IngredientPairing] = []
        if len(main_sub_ids) >= 2:
            pair_stmt = select(IngredientPairing).where(
                IngredientPairing.review_status == "approved",
                IngredientPairing.ingredient_a_id.in_(main_sub_ids),
                IngredientPairing.ingredient_b_id.in_(main_sub_ids),
            )
            pairings = list((await db.scalars(pair_stmt)).all())

        if recipe.pairing_explanation or pairings:
            lines: list[str] = []
            if recipe.pairing_explanation:
                lines.append(recipe.pairing_explanation)
            ing_name_by_id = {
                ri.ingredient_id: ri.ingredient.name
                for ri in recipe.recipe_ingredients
                if ri.ingredient
            }
            for p in pairings:
                na = ing_name_by_id.get(p.ingredient_a_id, str(p.ingredient_a_id))
                nb = ing_name_by_id.get(p.ingredient_b_id, str(p.ingredient_b_id))
                lines.append(f"- **{na} + {nb}**：{p.reason_summary}")

            return ok(
                request,
                {
                    "action": req.action,
                    "source": "db",
                    "quota_deducted": False,
                    "answer_title": f"《{recipe.title}》为什么这样搭配？",
                    "answer_markdown": "\n".join(lines),
                    "substitutions": [],
                    "citations": [],
                    "extra_data": {"pairing_count": len(pairings)},
                },
            )

    # 2. Missing an ingredient? -> DB hit first (zero quota cost)
    if req.action == "missing_ingredient":
        if req.missing_ingredient_id is None:
            raise AppException(ERR_VALIDATION, "请选择缺少的食材 missing_ingredient_id", http_status=400)

        target_ing = await db.scalar(select(Ingredient).where(Ingredient.id == req.missing_ingredient_id))
        target_name = target_ing.name if target_ing else str(req.missing_ingredient_id)

        subs = list(
            (
                await db.scalars(
                    select(IngredientSubstitution).where(
                        IngredientSubstitution.review_status == "approved",
                        IngredientSubstitution.original_ingredient_id == req.missing_ingredient_id,
                    )
                )
            ).all()
        )
        if subs:
            sub_ids = {s.substitute_ingredient_id for s in subs if s.substitute_ingredient_id is not None}
            name_map: dict[int, str] = {}
            if sub_ids:
                sub_ings = list((await db.scalars(select(Ingredient).where(Ingredient.id.in_(sub_ids)))).all())
                name_map = {si.id: si.name for si in sub_ings}

            sub_cards: list[dict] = []
            md_lines: list[str] = []
            for s in subs:
                sname = (
                    name_map.get(s.substitute_ingredient_id) if s.substitute_ingredient_id else None
                ) or s.substitute_name_fallback or "同类型食材"
                sub_cards.append(
                    {
                        "name": sname,
                        "applicable_context": s.applicable_context,
                        "ratio_hint": s.ratio_hint,
                        "flavor_impact": s.flavor_impact,
                    }
                )
                md_lines.append(f"- **{sname}**（{s.ratio_hint}）：{s.flavor_impact}")

            return ok(
                request,
                {
                    "action": req.action,
                    "source": "db",
                    "quota_deducted": False,
                    "answer_title": f"缺少【{target_name}】的替代方案",
                    "answer_markdown": "\n".join(md_lines),
                    "substitutions": sub_cards,
                    "citations": [],
                    "extra_data": {},
                },
            )

    # 3. RAG / LLM path (for how_better or DB misses)
    await assert_quota_available(db, current_user, "rag_ask")
    ing_names = " ".join(
        ri.ingredient.name
        for ri in recipe.recipe_ingredients
        if ri.ingredient and ri.role in {"main", "sub"}
    )
    query_text = req.user_question or f"{recipe.title} 怎么做得更好吃 关键操作 翻车原因"
    rag_query = f"{recipe.title} {ing_names} {query_text}".strip()
    citations = await search_knowledge(db, rag_query, top_k=4)

    evidence = list(citations)
    evidence.append(
        {
            "source_type": "recipe",
            "source_id": recipe.id,
            "title": recipe.title,
            "snippet": f"关键操作：{'；'.join(recipe.success_keys or [])}。易错点：{'；'.join(recipe.pitfalls or [])}",
        }
    )

    messages = build_rag_qa_messages(query_text, evidence)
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
                "action": req.action,
                "source": "rag_llm",
                "quota_deducted": True,
                "answer_title": str(llm_payload.get("answer_title") or f"《{recipe.title}》进阶技巧"),
                "answer_markdown": str(llm_payload["answer_markdown"]),
                "substitutions": [],
                "citations": citations,
                "extra_data": {},
            },
        )

    # Graceful fallback without deducting quota
    await record_quota_usage(db, current_user.id, "rag_ask", is_degraded=True)
    await db.commit()

    tips_lines = ["**核心提味与防翻车要点：**"]
    for sk in recipe.success_keys or []:
        tips_lines.append(f"- ✅ {sk}")
    for pf in recipe.pitfalls or []:
        tips_lines.append(f"- ⚠️ 避坑：{pf}")
    if recipe.seasoning_summary:
        tips_lines.append(f"- 🧂 调味比例：{recipe.seasoning_summary}")

    return ok(
        request,
        {
            "action": req.action,
            "source": "rag_fallback",
            "quota_deducted": False,
            "answer_title": f"《{recipe.title}》进阶烹饪建议",
            "answer_markdown": "\n".join(tips_lines),
            "substitutions": [],
            "citations": citations,
            "extra_data": {},
        },
    )
