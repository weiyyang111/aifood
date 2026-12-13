"""Recipe detail (with serving scaling) and three-feature Q&A schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RecipeIngredientOut(BaseModel):
    ingredient_id: int
    name: str
    role: str
    amount_value: float | None = None
    amount_unit: str | None = None
    amount_text: str
    is_optional: bool


class RecipeStepOut(BaseModel):
    step_no: int
    action: str
    duration_min: int
    resource_type: str
    heat: str | None = None
    is_parallelizable: bool = False


class RecipeDetailResponse(BaseModel):
    id: int
    title: str
    subtitle: str | None = None
    cuisine_type: str | None = None
    dish_role: str
    base_servings: int
    target_servings: int
    prep_time_min: int
    cook_time_min: int
    total_time_min: int
    difficulty: int
    estimated_cost_yuan: float | None = None
    spice_level: int
    taste_tags: list[str]
    scene_tags: list[str]
    required_appliances: list[str]
    allergen_tags: list[str]
    ingredients: list[RecipeIngredientOut]
    steps: list[RecipeStepOut]
    seasoning_summary: str | None = None
    success_keys: list[str]
    pitfalls: list[str]
    pairing_explanation: str | None = None
    cover_image_url: str | None = None


class RecipeAskRequest(BaseModel):
    action: Literal["why_pairing", "missing_ingredient", "how_better"]
    missing_ingredient_id: int | None = None
    user_question: str | None = Field(default=None, max_length=300)


class SubstitutionCard(BaseModel):
    name: str
    applicable_context: str = "通用"
    ratio_hint: str
    flavor_impact: str


class CitationItem(BaseModel):
    source_type: str
    source_id: int
    title: str
    snippet: str


class RecipeAskResponse(BaseModel):
    action: str
    source: Literal["db", "rag_llm", "rag_fallback"]
    quota_deducted: bool
    answer_title: str
    answer_markdown: str
    substitutions: list[SubstitutionCard] = Field(default_factory=list)
    citations: list[CitationItem] = Field(default_factory=list)
    extra_data: dict[str, Any] = Field(default_factory=dict)
