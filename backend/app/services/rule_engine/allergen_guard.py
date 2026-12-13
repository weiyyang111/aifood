"""Deterministic allergen hard-exclusion and conflict detection guardrails."""

from __future__ import annotations

from app.core.exceptions import ERR_ALLERGEN_CONFLICT, AppException
from app.models.knowledge import Ingredient, Recipe


def check_selected_ingredient_conflicts(
    selected_ingredients: list[Ingredient],
    allergens: set[str],
) -> None:
    """Block request (42201) if any user-selected ingredient matches an active allergen."""
    if not allergens:
        return

    conflicts: list[dict[str, str | int]] = []
    for ing in selected_ingredients:
        if ing.allergen_tag and ing.allergen_tag in allergens:
            conflicts.append(
                {
                    "ingredient_id": ing.id,
                    "name": ing.name,
                    "allergen_tag": ing.allergen_tag,
                }
            )

    if conflicts:
        names = "、".join(str(c["name"]) for c in conflicts)
        raise AppException(
            ERR_ALLERGEN_CONFLICT,
            f"您已设置对【{names}】相关过敏原忌口，已为您阻断包含该食材的推荐请求",
            http_status=422,
            data={
                "conflicting_ingredients": conflicts,
                "allergens": sorted({str(c["allergen_tag"]) for c in conflicts}),
            },
        )


def filter_recipes_by_allergens(recipes: list[Recipe], allergens: set[str]) -> list[Recipe]:
    """Hard-exclude any recipe whose aggregated `allergen_tags` intersects `allergens`."""
    if not allergens:
        return recipes
    return [r for r in recipes if not (set(r.allergen_tags or []) & allergens)]
