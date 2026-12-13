"""Meal recommendation (have ingredients & scene) and parallel cooking schedule routes."""

from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ERR_NOT_FOUND, ERR_VALIDATION, AppException
from app.core.redis import cache_client
from app.core.security import get_current_user
from app.middlewares.quota import (
    assert_quota_available,
    get_daily_quota_remaining,
    record_quota_usage,
)
from app.models.business import CookingSchedule, MealPlan
from app.models.knowledge import Ingredient, Recipe
from app.models.user import User
from app.schemas.common import ok
from app.schemas.meal import (
    CookingScheduleRequest,
    RecommendByIngredientsRequest,
    RecommendBySceneRequest,
)
from app.services.ai_orchestrator.client import ai_client
from app.services.ai_orchestrator.prompts import build_meal_plan_messages, build_schedule_messages
from app.services.rule_engine.allergen_guard import check_selected_ingredient_conflicts
from app.services.rule_engine.recipe_matcher import (
    build_rule_plans,
    recall_candidates,
    recommend_by_scene,
    validate_llm_plans,
)
from app.services.rule_engine.schedule_validator import (
    build_parallel_schedule,
    validate_and_repair_timeline,
)

router = APIRouter(prefix="/meals", tags=["Meals & Cooking Schedule"])


def _build_recommend_cache_key(
    req: RecommendByIngredientsRequest,
    merged_allergens: set[str],
    disliked_ids: set[int],
) -> str:
    sorted_ings = ",".join(str(x) for x in sorted(set(req.ingredient_ids)))
    sorted_algs = ",".join(sorted(merged_allergens)) or "none"
    sorted_dis = ",".join(str(x) for x in sorted(disliked_ids)) or "none"
    return (
        f"rec:ing:{sorted_ings}:p{req.servings}:t{req.max_minutes or 0}"
        f":s{req.stove_count}:pan{int(req.assume_common_pantry)}:alg_{sorted_algs}:dis_{sorted_dis}"
    )


@router.post("/recommend-by-ingredients")
async def recommend_by_ingredients(
    req: RecommendByIngredientsRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Recall approved recipes with allergen hard-exclusion and return 3 differentiated plans."""
    unique_ids = list(dict.fromkeys(req.ingredient_ids))
    selected_ings = list(
        (
            await db.scalars(
                select(Ingredient).where(
                    Ingredient.id.in_(unique_ids),
                    Ingredient.review_status == "approved",
                )
            )
        ).all()
    )
    if not selected_ings:
        raise AppException(ERR_VALIDATION, "未找到有效的已审核食材 ID", http_status=400)

    merged_allergens = set(current_user.allergen_tags or []) | {
        a.strip() for a in req.extra_exclude_allergens if a.strip()
    }
    check_selected_ingredient_conflicts(selected_ings, merged_allergens)

    disliked_ids = set(current_user.disliked_ingredients or [])
    cache_key = _build_recommend_cache_key(req, merged_allergens, disliked_ids)

    cached_plans = None if req.use_rule_only else await cache_client.get_json(cache_key)
    trace_id = f"tr_{uuid4().hex[:12]}"

    if cached_plans is not None:
        meal_plan = MealPlan(
            user_id=current_user.id,
            source_entry="have_ingredients",
            input_ingredient_ids=unique_ids,
            constraints_json={
                "servings": req.servings,
                "max_minutes": req.max_minutes,
                "stove_count": req.stove_count,
                "allergens": sorted(merged_allergens),
            },
            plans_payload=cached_plans,
            is_degraded=False,
            ai_trace_id=trace_id,
        )
        db.add(meal_plan)
        await db.commit()
        await db.refresh(meal_plan)

        quota_map = await get_daily_quota_remaining(db, current_user)
        return ok(
            request,
            {
                "meal_plan_id": meal_plan.id,
                "degraded": False,
                "cache_hit": True,
                "quota_remaining": quota_map.get("ai_meal_recommend"),
                "plans": cached_plans,
            },
        )

    candidates = await recall_candidates(
        db,
        user_ingredient_ids=unique_ids,
        allergens=merged_allergens,
        disliked_ingredient_ids=disliked_ids,
        max_minutes=req.max_minutes,
        stove_count=req.stove_count,
        assume_common_pantry=req.assume_common_pantry,
        limit=15,
    )
    rule_plans = build_rule_plans(candidates, servings=req.servings, stove_count=req.stove_count)

    degraded = False
    final_plans = rule_plans

    if not req.use_rule_only and candidates:
        await assert_quota_available(db, current_user, "ai_meal_recommend")

        compact_candidates = [
            {
                "recipe_id": c.recipe.id,
                "title": c.recipe.title,
                "dish_role": c.recipe.dish_role,
                "cook_time_min": int(c.recipe.cook_time_min),
                "total_time_min": int(c.recipe.total_time_min),
                "missing_ingredients": [m["name"] for m in c.missing_items],
                "taste_tags": list(c.recipe.taste_tags or []),
            }
            for c in candidates[:10]
        ]
        messages = build_meal_plan_messages(
            compact_candidates,
            servings=req.servings,
            max_minutes=req.max_minutes,
            stove_count=req.stove_count,
        )
        llm_payload, usage, llm_degraded = await ai_client.chat_json(messages)
        if llm_degraded:
            degraded = True
            await record_quota_usage(db, current_user.id, "ai_meal_recommend", is_degraded=True)
        else:
            validated_plans, invalid_fallback = validate_llm_plans(
                llm_payload,
                candidates,
                merged_allergens,
                rule_plans,
                req.stove_count,
            )
            final_plans = validated_plans
            degraded = invalid_fallback
            await record_quota_usage(
                db,
                current_user.id,
                "ai_meal_recommend",
                tokens_input=usage["tokens_input"],
                tokens_output=usage["tokens_output"],
                estimated_cost_fen=usage["estimated_cost_fen"],
                is_degraded=invalid_fallback,
            )
            if not invalid_fallback:
                await cache_client.set_json(cache_key, final_plans, ttl_seconds=21600)

    meal_plan = MealPlan(
        user_id=current_user.id,
        source_entry="have_ingredients",
        input_ingredient_ids=unique_ids,
        constraints_json={
            "servings": req.servings,
            "max_minutes": req.max_minutes,
            "stove_count": req.stove_count,
            "allergens": sorted(merged_allergens),
        },
        plans_payload=final_plans,
        is_degraded=degraded,
        ai_trace_id=trace_id,
    )
    db.add(meal_plan)
    await db.commit()
    await db.refresh(meal_plan)

    quota_map = await get_daily_quota_remaining(db, current_user)
    return ok(
        request,
        {
            "meal_plan_id": meal_plan.id,
            "degraded": degraded,
            "cache_hit": False,
            "quota_remaining": quota_map.get("ai_meal_recommend"),
            "plans": final_plans,
        },
    )


@router.post("/{plan_id}/cooking-schedule")
async def generate_cooking_schedule(
    plan_id: int,
    req: CookingScheduleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Generate a conflict-free parallel cooking timeline for 1-4 dishes."""
    linked_plan_id: int | None = None
    existing_for_plan = False
    if plan_id > 0:
        plan = await db.scalar(
            select(MealPlan).where(MealPlan.id == plan_id, MealPlan.user_id == current_user.id)
        )
        if plan is None:
            raise AppException(ERR_NOT_FOUND, "未找到对应的推荐方案记录", http_status=404)
        linked_plan_id = plan.id
        prior = await db.scalar(
            select(CookingSchedule.id).where(
                CookingSchedule.user_id == current_user.id,
                CookingSchedule.meal_plan_id == plan.id,
            )
        )
        existing_for_plan = prior is not None

    recipes_raw = list(
        (
            await db.scalars(
                select(Recipe).where(
                    Recipe.id.in_(req.recipe_ids),
                    Recipe.review_status == "approved",
                )
            )
        ).all()
    )
    by_id = {r.id: r for r in recipes_raw}
    ordered_recipes = [by_id[rid] for rid in req.recipe_ids if rid in by_id]
    if not ordered_recipes:
        raise AppException(ERR_NOT_FOUND, "未找到可规划的菜谱", http_status=404)

    stove_count = req.appliances.stove_count
    has_rc = req.appliances.has_rice_cooker
    cook_rice = req.appliances.cook_rice

    schedule_data: dict | None = None
    if ai_client.is_configured:
        if not existing_for_plan:
            await assert_quota_available(db, current_user, "cooking_schedule")
        recipes_payload = [
            {
                "recipe_id": r.id,
                "title": r.title,
                "steps": r.steps_json,
            }
            for r in ordered_recipes
        ]
        messages = build_schedule_messages(
            recipes_payload,
            stove_count=stove_count,
            has_rice_cooker=has_rc,
            cook_rice=cook_rice,
        )
        llm_payload, usage, llm_degraded = await ai_client.chat_json(messages)
        if not llm_degraded and llm_payload and isinstance(llm_payload.get("timeline_steps"), list):
            schedule_data = validate_and_repair_timeline(
                llm_payload["timeline_steps"],
                stove_count=stove_count,
            )
            if not existing_for_plan:
                await record_quota_usage(
                    db,
                    current_user.id,
                    "cooking_schedule",
                    tokens_input=usage["tokens_input"],
                    tokens_output=usage["tokens_output"],
                    estimated_cost_fen=usage["estimated_cost_fen"],
                    is_degraded=False,
                )
        elif not existing_for_plan:
            await record_quota_usage(db, current_user.id, "cooking_schedule", is_degraded=True)

    if schedule_data is None:
        schedule_data = build_parallel_schedule(
            ordered_recipes,
            stove_count=stove_count,
            has_rice_cooker=has_rc,
            cook_rice=cook_rice,
        )

    schedule = CookingSchedule(
        user_id=current_user.id,
        meal_plan_id=linked_plan_id,
        recipe_ids=[r.id for r in ordered_recipes],
        appliance_config={
            "stove_count": stove_count,
            "has_rice_cooker": has_rc,
            "cook_rice": cook_rice,
        },
        serial_minutes=schedule_data["serial_total_minutes"],
        parallel_minutes=schedule_data["parallel_total_minutes"],
        timeline_steps=schedule_data["timeline_steps"],
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)

    quota_map = await get_daily_quota_remaining(db, current_user)
    return ok(
        request,
        {
            "schedule_id": schedule.id,
            **schedule_data,
            "quota_remaining": quota_map.get("cooking_schedule"),
        },
    )


@router.post("/recommend-by-scene")
async def recommend_meal_by_scene(
    req: RecommendBySceneRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Scene-based recommendation (10 preset scenes) with single-dish swap support."""
    allergens = set(current_user.allergen_tags or [])
    excluded = set(current_user.disliked_ingredients or []) | set(req.exclude_ingredient_ids)

    scene_title, recipes_summary, est_min = await recommend_by_scene(
        db,
        scene_code=req.scene_code,
        allergens=allergens,
        exclude_ingredient_ids=excluded,
        replace_recipe_id=req.replace_recipe_id,
        current_recipe_ids=req.current_recipe_ids,
    )

    meal_plan = MealPlan(
        user_id=current_user.id,
        source_entry="today_what",
        input_ingredient_ids=[],
        constraints_json={
            "scene_code": req.scene_code,
            "servings": req.servings,
            "exclude_ingredient_ids": sorted(excluded),
        },
        plans_payload=recipes_summary,
        is_degraded=False,
    )
    db.add(meal_plan)
    await db.commit()
    await db.refresh(meal_plan)

    return ok(
        request,
        {
            "meal_plan_id": meal_plan.id,
            "scene_code": req.scene_code,
            "scene_title": scene_title,
            "estimated_total_minutes": est_min,
            "recipes": recipes_summary,
        },
    )
