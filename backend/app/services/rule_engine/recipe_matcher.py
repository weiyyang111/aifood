"""L1 SQL/ORM recipe recall, rule-based 3-plan assembly, LLM validation, and scene recommendations."""

from __future__ import annotations

from dataclasses import dataclass, field
import random

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.knowledge import Ingredient, Recipe, RecipeIngredient
from app.services.rule_engine.allergen_guard import filter_recipes_by_allergens


@dataclass
class CandidateRecipe:
    recipe: Recipe
    required_count: int
    matched_count: int
    missing_items: list[dict] = field(default_factory=list)
    match_ratio: float = 0.0


SCENE_CONFIGS: dict[str, dict] = {
    "quick_10m": {
        "title": "10分钟快手菜",
        "roles": ["veg_side", "meat_main"],
        "max_minutes": 18,
    },
    "dinner_30m": {
        "title": "下班回家做饭 · 30分钟两菜一汤",
        "roles": ["meat_main", "veg_side", "soup"],
        "max_minutes": 35,
    },
    "solo_meal": {
        "title": "一个人好好吃饭",
        "roles": ["staple", "veg_side"],
        "max_minutes": 30,
    },
    "family_three": {
        "title": "一家三口 · 两菜一汤",
        "roles": ["meat_main", "veg_side", "soup"],
        "max_minutes": 45,
    },
    "weekend_feast": {
        "title": "周末改善生活 · 丰盛一桌",
        "roles": ["meat_main", "meat_main", "veg_side", "soup"],
        "max_minutes": 90,
    },
    "meatless": {
        "title": "今天不想吃肉 · 清爽素食",
        "roles": ["veg_side", "soup"],
        "max_minutes": 35,
    },
    "budget_20": {
        "title": "经济实惠家常菜",
        "roles": ["meat_main", "veg_side"],
        "max_minutes": 35,
    },
    "fridge_clear": {
        "title": "冰箱清库存 · 灵活组合",
        "roles": ["meat_main", "veg_side"],
        "max_minutes": 35,
    },
    "kids_fav": {
        "title": "孩子喜欢吃 · 营养少辣",
        "roles": ["meat_main", "veg_side", "soup"],
        "max_minutes": 40,
    },
    "light_diet": {
        "title": "清淡少油盐 · 温和养胃",
        "roles": ["veg_side", "soup"],
        "max_minutes": 35,
    },
}


def _recipe_to_card_summary(recipe: Recipe) -> dict:
    return {
        "recipe_id": recipe.id,
        "title": recipe.title,
        "dish_role": recipe.dish_role,
        "cook_time_min": int(recipe.cook_time_min),
        "total_time_min": int(recipe.total_time_min or (recipe.prep_time_min + recipe.cook_time_min)),
        "cover_image_url": recipe.cover_image_url,
    }


async def recall_candidates(
    db: AsyncSession,
    *,
    user_ingredient_ids: list[int],
    allergens: set[str],
    disliked_ingredient_ids: set[int] | None = None,
    max_minutes: int | None = None,
    stove_count: int = 2,
    assume_common_pantry: bool = True,
    limit: int = 15,
) -> list[CandidateRecipe]:
    """Recall approved recipes scored by user ingredient coverage with allergen hard exclusion."""
    stmt = (
        select(Recipe)
        .where(Recipe.review_status == "approved")
        .options(selectinload(Recipe.recipe_ingredients).selectinload(RecipeIngredient.ingredient))
    )
    recipes = list((await db.scalars(stmt)).all())
    recipes = filter_recipes_by_allergens(recipes, allergens)

    user_set = set(user_ingredient_ids)
    disliked = disliked_ingredient_ids or set()

    candidates: list[CandidateRecipe] = []
    relaxed_candidates: list[CandidateRecipe] = []

    for recipe in recipes:
        total_min = int(recipe.total_time_min or (recipe.prep_time_min + recipe.cook_time_min))
        if max_minutes is not None and total_min > max_minutes:
            continue

        req_appliances = set(recipe.required_appliances or ["stove"])
        if stove_count == 0 and "stove" in req_appliances:
            continue

        # Disliked ingredients filter on main/sub required ingredients
        has_disliked = any(
            ri.ingredient_id in disliked and ri.role in {"main", "sub"}
            for ri in recipe.recipe_ingredients
        )
        if has_disliked:
            continue

        required_items = [
            ri
            for ri in recipe.recipe_ingredients
            if ri.role in {"main", "sub"}
            and not ri.is_optional
            and not (assume_common_pantry and ri.ingredient and ri.ingredient.is_common_pantry)
        ]

        if not required_items:
            required_items = [ri for ri in recipe.recipe_ingredients if ri.role == "main"]

        required_count = len(required_items)
        matched_count = 0
        missing_items: list[dict] = []

        for ri in required_items:
            if ri.ingredient_id in user_set:
                matched_count += 1
            else:
                missing_items.append(
                    {
                        "ingredient_id": ri.ingredient_id,
                        "name": ri.ingredient.name if ri.ingredient else str(ri.ingredient_id),
                    }
                )

        if matched_count < 1:
            continue

        ratio = round(matched_count / max(required_count, 1), 3)
        cand = CandidateRecipe(
            recipe=recipe,
            required_count=required_count,
            matched_count=matched_count,
            missing_items=missing_items,
            match_ratio=ratio,
        )
        if len(missing_items) <= 2:
            candidates.append(cand)
        elif len(missing_items) <= 3:
            relaxed_candidates.append(cand)

    candidates.sort(key=lambda c: (len(c.missing_items), -c.match_ratio, int(c.recipe.total_time_min)))
    if len(candidates) < 3 and relaxed_candidates:
        relaxed_candidates.sort(
            key=lambda c: (len(c.missing_items), -c.match_ratio, int(c.recipe.total_time_min))
        )
        candidates.extend(relaxed_candidates)

    return candidates[:limit]


def _estimate_parallel_minutes(recipes: list[Recipe], stove_count: int) -> int:
    if not recipes:
        return 0
    if len(recipes) == 1:
        return int(recipes[0].total_time_min or (recipes[0].prep_time_min + recipes[0].cook_time_min))
    totals = [int(r.total_time_min or (r.prep_time_min + r.cook_time_min)) for r in recipes]
    if stove_count >= 2:
        return max(totals) + min(5, sum(totals) // 6)
    return sum(totals) - sum(int(r.prep_time_min) // 2 for r in recipes[1:])


def _pick_complementary_pair(pool: list[CandidateRecipe], exclude_ids: set[int] | None = None) -> list[CandidateRecipe]:
    """Pick 1-2 dishes preferring distinct dish_role (e.g., meat_main + veg_side/soup)."""
    filtered = [c for c in pool if not exclude_ids or c.recipe.id not in exclude_ids]
    if not filtered:
        filtered = pool
    if not filtered:
        return []

    first = filtered[0]
    chosen = [first]
    for cand in filtered[1:]:
        if cand.recipe.id == first.recipe.id:
            continue
        if cand.recipe.dish_role != first.recipe.dish_role:
            chosen.append(cand)
            break
    if len(chosen) == 1 and len(filtered) > 1:
        chosen.append(filtered[1])
    return chosen


def build_rule_plans(
    candidates: list[CandidateRecipe],
    *,
    servings: int = 2,
    stove_count: int = 2,
) -> list[dict]:
    """Deterministically build 3 differentiated meal plans from recalled candidates."""
    if not candidates:
        return []

    zero_missing = [c for c in candidates if len(c.missing_items) == 0]
    few_missing = [c for c in candidates if 1 <= len(c.missing_items) <= 2]

    # Plan 1: direct_make
    if zero_missing:
        p1_cands = _pick_complementary_pair(zero_missing)
        p1_title = "方案一：现有食材直接做 · 零补料"
        p1_extra: list[dict] = []
        p1_reason = "全部使用您现有食材与基础调料即可完成，无需额外采买。"
    else:
        p1_cands = [candidates[0]]
        p1_title = "方案一：最接近现有食材（暂无完全零补料菜谱）"
        p1_extra = [
            {
                "ingredient_id": m["ingredient_id"],
                "name": m["name"],
                "reason": "该方案当前最省料，仅需补充此核心食材即可出锅",
            }
            for m in candidates[0].missing_items
        ]
        p1_reason = "当前所选食材暂未凑齐零缺料整菜，已优先推荐缺料最少的一套。"

    p1_recipes = [c.recipe for c in p1_cands]
    p1_ids = {r.id for r in p1_recipes}

    # Plan 2: add_few (supplement 1-2 common items for fuller meal)
    p2_pool = few_missing if few_missing else candidates
    p2_cands = _pick_complementary_pair(p2_pool, exclude_ids=p1_ids)
    if not p2_cands:
        p2_cands = p1_cands
    p2_recipes = [c.recipe for c in p2_cands]
    extra_seen: set[int] = set()
    p2_extra: list[dict] = []
    for c in p2_cands:
        for m in c.missing_items:
            if m["ingredient_id"] not in extra_seen:
                extra_seen.add(m["ingredient_id"])
                p2_extra.append(
                    {
                        "ingredient_id": m["ingredient_id"],
                        "name": m["name"],
                        "reason": f"补充「{m['name']}」即可完成「{c.recipe.title}」，口感与风味更完整",
                    }
                )
    p2_extra = p2_extra[:3]

    # Plan 3: creative (varied flavor or dish combination)
    p2_ids = {r.id for r in p2_recipes}
    p3_pool = [c for c in candidates if c.recipe.id not in p1_ids]
    if not p3_pool:
        p3_pool = [c for c in candidates if c.recipe.id not in p2_ids] or candidates
    p3_cands = _pick_complementary_pair(p3_pool)
    p3_recipes = [c.recipe for c in p3_cands]
    p3_extra_seen: set[int] = set()
    p3_extra: list[dict] = []
    for c in p3_cands:
        for m in c.missing_items:
            if m["ingredient_id"] not in p3_extra_seen:
                p3_extra_seen.add(m["ingredient_id"])
                p3_extra.append(
                    {
                        "ingredient_id": m["ingredient_id"],
                        "name": m["name"],
                        "reason": f"用于风味变化菜品「{c.recipe.title}」",
                    }
                )
    p3_extra = p3_extra[:2]

    return [
        {
            "plan_key": "direct_make",
            "plan_title": p1_title,
            "estimated_total_minutes": _estimate_parallel_minutes(p1_recipes, stove_count),
            "extra_ingredients_needed": p1_extra,
            "pairing_reason": p1_reason,
            "recipes": [_recipe_to_card_summary(r) for r in p1_recipes],
        },
        {
            "plan_key": "add_few",
            "plan_title": "方案二：少量补料更丰盛 · 家常均衡",
            "estimated_total_minutes": _estimate_parallel_minutes(p2_recipes, stove_count),
            "extra_ingredients_needed": p2_extra,
            "pairing_reason": "顺手补 1~2 样常见辅料即可提升营养与餐桌丰富度。",
            "recipes": [_recipe_to_card_summary(r) for r in p2_recipes],
        },
        {
            "plan_key": "creative",
            "plan_title": "方案三：换个口味 · 创意搭配",
            "estimated_total_minutes": _estimate_parallel_minutes(p3_recipes, stove_count),
            "extra_ingredients_needed": p3_extra,
            "pairing_reason": f"面向 {servings} 人餐桌切换不同味型组合，避免常吃食材味觉疲劳。",
            "recipes": [_recipe_to_card_summary(r) for r in p3_recipes],
        },
    ]


def validate_llm_plans(
    llm_payload: dict | None,
    candidates: list[CandidateRecipe],
    allergens: set[str],
    rule_fallback_plans: list[dict],
    stove_count: int,
) -> tuple[list[dict], bool]:
    """Enforce Section 3.3.1 guardrails on LLM plans; replace invalid/hallucinated entries cleanly."""
    if not llm_payload or not isinstance(llm_payload.get("plans"), list):
        return rule_fallback_plans, True

    cand_by_id = {c.recipe.id: c for c in candidates}
    fallback_by_key = {p["plan_key"]: p for p in rule_fallback_plans}
    raw_by_key: dict[str, dict] = {}
    for item in llm_payload["plans"]:
        if isinstance(item, dict) and item.get("plan_key") or item.get("plan_type"):
            key = item.get("plan_key") or item.get("plan_type")
            raw_by_key[key] = item

    validated: list[dict] = []
    for key in ("direct_make", "add_few", "creative"):
        raw = raw_by_key.get(key)
        fallback = fallback_by_key.get(key)
        if raw is None:
            if fallback:
                validated.append(fallback)
            continue

        r_ids = [rid for rid in raw.get("recipe_ids", []) if isinstance(rid, int) and rid in cand_by_id]
        if not r_ids:
            if fallback:
                validated.append(fallback)
            continue

        selected_cands = [cand_by_id[rid] for rid in r_ids[:3]]
        selected_recipes = [c.recipe for c in selected_cands]

        # Secondary allergen check
        if any(set(r.allergen_tags or []) & allergens for r in selected_recipes):
            if fallback:
                validated.append(fallback)
            continue

        # Zero-missing check for direct_make when rule fallback had zero-missing options
        if key == "direct_make":
            has_zero_rule = fallback is not None and len(fallback.get("extra_ingredients_needed", [])) == 0
            if has_zero_rule and any(len(c.missing_items) > 0 for c in selected_cands):
                validated.append(fallback)  # type: ignore[arg-type]
                continue

        extra_seen: set[int] = set()
        computed_extras: list[dict] = []
        raw_reason_map = {
            str(e.get("name", "")): str(e.get("reason", ""))
            for e in raw.get("extra_ingredients_needed", [])
            if isinstance(e, dict)
        }
        for c in selected_cands:
            for m in c.missing_items:
                if m["ingredient_id"] not in extra_seen:
                    extra_seen.add(m["ingredient_id"])
                    computed_extras.append(
                        {
                            "ingredient_id": m["ingredient_id"],
                            "name": m["name"],
                            "reason": raw_reason_map.get(m["name"]) or "搭配该菜品所需补充食材",
                        }
                    )

        est_minutes = raw.get("estimated_total_minutes")
        if not isinstance(est_minutes, int) or est_minutes <= 0:
            est_minutes = _estimate_parallel_minutes(selected_recipes, stove_count)

        validated.append(
            {
                "plan_key": key,
                "plan_title": str(raw.get("plan_title") or (fallback["plan_title"] if fallback else key))[:80],
                "estimated_total_minutes": est_minutes,
                "extra_ingredients_needed": computed_extras,
                "pairing_reason": str(
                    raw.get("pairing_reason") or (fallback["pairing_reason"] if fallback else "经典风味搭配")
                )[:200],
                "recipes": [_recipe_to_card_summary(r) for r in selected_recipes],
            }
        )

    return validated, False


async def recommend_by_scene(
    db: AsyncSession,
    *,
    scene_code: str,
    allergens: set[str],
    exclude_ingredient_ids: set[int],
    replace_recipe_id: int | None = None,
    current_recipe_ids: list[int] | None = None,
) -> tuple[str, list[dict], int]:
    """Recommend or single-dish swap for the 10 preset scenes in 「今天吃什么」."""
    cfg = SCENE_CONFIGS.get(
        scene_code,
        {"title": "家常推荐", "roles": ["meat_main", "veg_side"], "max_minutes": 45},
    )

    stmt = (
        select(Recipe)
        .where(Recipe.review_status == "approved")
        .options(selectinload(Recipe.recipe_ingredients))
    )
    all_recipes = filter_recipes_by_allergens(list((await db.scalars(stmt)).all()), allergens)

    def _not_excluded(r: Recipe) -> bool:
        if not exclude_ingredient_ids:
            return True
        return not any(
            ri.ingredient_id in exclude_ingredient_ids and ri.role in {"main", "sub"}
            for ri in r.recipe_ingredients
        )

    eligible = [r for r in all_recipes if _not_excluded(r)]
    scene_matched = [r for r in eligible if scene_code in (r.scene_tags or [])]
    if len(scene_matched) < 3:
        max_m = int(cfg["max_minutes"])
        scene_matched.extend(
            [r for r in eligible if r not in scene_matched and int(r.total_time_min) <= max_m]
        )
    if not scene_matched:
        scene_matched = eligible

    by_id = {r.id: r for r in all_recipes}

    # Single-dish swap path
    if replace_recipe_id is not None and current_recipe_ids:
        target = by_id.get(replace_recipe_id)
        desired_role = target.dish_role if target else None
        keep_ids = {rid for rid in current_recipe_ids if rid != replace_recipe_id}
        pool = [
            r
            for r in scene_matched
            if r.id not in keep_ids and r.id != replace_recipe_id and (desired_role is None or r.dish_role == desired_role)
        ]
        if not pool:
            pool = [r for r in scene_matched if r.id not in keep_ids and r.id != replace_recipe_id]
        replacement = random.choice(pool) if pool else target

        result_recipes: list[Recipe] = []
        for rid in current_recipe_ids:
            if rid == replace_recipe_id and replacement is not None:
                result_recipes.append(replacement)
            elif rid in by_id:
                result_recipes.append(by_id[rid])
        est = _estimate_parallel_minutes(result_recipes, stove_count=2)
        return cfg["title"], [_recipe_to_card_summary(r) for r in result_recipes], est

    # Full table pick
    shuffled = list(scene_matched)
    random.shuffle(shuffled)
    chosen: list[Recipe] = []
    chosen_ids: set[int] = set(current_recipe_ids or [])

    for role in cfg["roles"]:
        role_pool = [r for r in shuffled if r.dish_role == role and r.id not in chosen_ids]
        if not role_pool:
            role_pool = [r for r in shuffled if r.dish_role == role and r.id not in {x.id for x in chosen}]
        if not role_pool:
            role_pool = [r for r in shuffled if r.id not in {x.id for x in chosen}]
        if role_pool:
            pick = role_pool[0]
            chosen.append(pick)
            chosen_ids.add(pick.id)

    est = _estimate_parallel_minutes(chosen, stove_count=2)
    return cfg["title"], [_recipe_to_card_summary(r) for r in chosen], est
