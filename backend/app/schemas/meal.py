"""Meal recommendation, scene recommendation, and parallel cooking schedule schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RecommendByIngredientsRequest(BaseModel):
    ingredient_ids: list[int] = Field(..., min_length=1, max_length=12)
    servings: int = Field(default=2, ge=1, le=12)
    max_minutes: int | None = Field(default=None, ge=5, le=240)
    stove_count: int = Field(default=2, ge=0, le=2)
    assume_common_pantry: bool = True
    extra_exclude_allergens: list[str] = Field(default_factory=list)
    use_rule_only: bool = False


class ExtraIngredientNeeded(BaseModel):
    ingredient_id: int | None = None
    name: str
    reason: str = "补充该食材可搭配出更完整风味"


class PlanRecipeSummary(BaseModel):
    recipe_id: int
    title: str
    dish_role: str
    cook_time_min: int
    total_time_min: int
    cover_image_url: str | None = None


class MealPlanCard(BaseModel):
    plan_key: Literal["direct_make", "add_few", "creative"]
    plan_title: str
    estimated_total_minutes: int
    extra_ingredients_needed: list[ExtraIngredientNeeded] = Field(default_factory=list)
    pairing_reason: str
    recipes: list[PlanRecipeSummary]


class RecommendByIngredientsResponse(BaseModel):
    meal_plan_id: int
    degraded: bool
    cache_hit: bool
    quota_remaining: int | None
    plans: list[MealPlanCard]


class ApplianceConfigIn(BaseModel):
    stove_count: int = Field(default=2, ge=0, le=2)
    has_rice_cooker: bool = True
    cook_rice: bool = False


class CookingScheduleRequest(BaseModel):
    plan_key: str = "direct_make"
    recipe_ids: list[int] = Field(..., min_length=1, max_length=4)
    appliances: ApplianceConfigIn = Field(default_factory=ApplianceConfigIn)

    @field_validator("recipe_ids")
    @classmethod
    def deduplicate_keep_order(cls, v: list[int]) -> list[int]:
        seen: set[int] = set()
        out: list[int] = []
        for item in v:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out


class TimelineStepOut(BaseModel):
    step_id: int
    start_min: int
    end_min: int
    station: str
    station_label: str
    recipe_id: int
    recipe_title: str
    instruction: str
    duration_sec: int
    need_timer: bool


class CookingScheduleResponse(BaseModel):
    schedule_id: int
    serial_total_minutes: int
    parallel_total_minutes: int
    saved_minutes: int
    stations_used: list[str]
    timeline_steps: list[TimelineStepOut]
    quota_remaining: int | None


class RecommendBySceneRequest(BaseModel):
    scene_code: str = Field(..., min_length=1, max_length=32)
    servings: int = Field(default=2, ge=1, le=12)
    exclude_ingredient_ids: list[int] = Field(default_factory=list)
    replace_recipe_id: int | None = None
    current_recipe_ids: list[int] = Field(default_factory=list)


class RecommendBySceneResponse(BaseModel):
    meal_plan_id: int
    scene_code: str
    scene_title: str
    estimated_total_minutes: int
    recipes: list[PlanRecipeSummary]
