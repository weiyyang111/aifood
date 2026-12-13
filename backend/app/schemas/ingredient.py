"""Ingredient search suggestion and 10-dimension profile schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class IngredientSuggestItem(BaseModel):
    id: int
    name: str
    aliases: list[str]
    pinyin_abbr: str | None = None
    category: str
    is_common_pantry: bool
    is_quick_pill: bool
    allergen_tag: str | None = None


class IngredientSuggestResponse(BaseModel):
    items: list[IngredientSuggestItem]
    quick_pills: list[IngredientSuggestItem] = Field(default_factory=list)


class IngredientProfileBlock(BaseModel):
    characteristics: str | None = None
    selection_tips: str | None = None
    storage_guide: dict[str, Any] = Field(default_factory=dict)
    prep_guide: str | None = None
    cooking_science: str | None = None
    common_pitfalls: str | None = None
    safety_notes: str | None = None


class IngredientPairingOut(BaseModel):
    ingredient_id: int
    name: str
    pairing_score: int
    synergy_type: str
    reason_summary: str
    science_basis: str | None = None


class IngredientSubSummaryOut(BaseModel):
    name: str
    applicable_context: str
    ratio_hint: str
    flavor_impact: str


class RelatedRecipeSummaryOut(BaseModel):
    recipe_id: int
    title: str
    dish_role: str
    cook_time_min: int


class IngredientDetailResponse(BaseModel):
    id: int
    name: str
    aliases: list[str]
    category: str
    allergen_tag: str | None = None
    avg_price_per_500g: float | None = None
    review_status: str
    profile: IngredientProfileBlock
    recommended_methods: list[str]
    top_pairings: list[IngredientPairingOut]
    substitutions: list[IngredientSubSummaryOut]
    related_recipes: list[RelatedRecipeSummaryOut]
