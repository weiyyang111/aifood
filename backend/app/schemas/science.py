"""Kitchen science library and culinary calculator tool schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.recipe import CitationItem


class ScienceArticleSummary(BaseModel):
    id: int
    title: str
    library_type: str
    one_line_conclusion: str
    safety_level: str
    review_status: str
    reviewed_by: str | None = None
    view_count: int


class ScienceArticleListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ScienceArticleSummary]


class ScienceArticleDetail(BaseModel):
    id: int
    title: str
    library_type: str
    one_line_conclusion: str
    comparison_media: list[dict[str, Any]] = Field(default_factory=list)
    scientific_principle: str
    correct_method: str
    exceptions_and_limits: str | None = None
    related_ingredients: list[dict[str, Any]] = Field(default_factory=list)
    related_recipes: list[dict[str, Any]] = Field(default_factory=list)
    source_reference: str | None = None
    safety_level: str
    review_status: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    view_count: int


class ScienceAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=300)


class ScienceAskResponse(BaseModel):
    source: str
    quota_deducted: bool
    answer_markdown: str
    citations: list[CitationItem] = Field(default_factory=list)


class FormulaOut(BaseModel):
    id: int
    formula_code: str
    title: str
    category: str
    base_weight_g: int
    items_json: list[dict[str, Any]]
    usage_tips: str | None = None


class SubstitutionOut(BaseModel):
    id: int
    original_ingredient_id: int
    original_name: str
    substitute_ingredient_id: int | None = None
    substitute_name: str
    applicable_context: str
    ratio_hint: str
    flavor_impact: str
