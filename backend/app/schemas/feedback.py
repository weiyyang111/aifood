"""Favorites, cooking feedbacks, and analytics event schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class FavoriteCreateRequest(BaseModel):
    target_type: Literal["recipe", "science_article", "meal_plan"]
    target_id: int = Field(..., gt=0)


class FavoriteDeleteRequest(BaseModel):
    target_type: Literal["recipe", "science_article", "meal_plan"]
    target_id: int = Field(..., gt=0)


class FavoriteItemOut(BaseModel):
    id: int
    target_type: str
    target_id: int
    title: str | None = None
    created_at: datetime


class FeedbackCreateRequest(BaseModel):
    meal_plan_id: int | None = Field(default=None, gt=0)
    recipe_id: int | None = Field(default=None, gt=0)
    rating_tag: Literal[
        "loved",
        "okay",
        "disliked",
        "too_complex",
        "too_expensive",
        "too_slow",
        "make_again",
    ]
    actual_minutes: int | None = Field(default=None, ge=1, le=300)
    note: str | None = Field(default=None, max_length=240)


class FeedbackItemOut(BaseModel):
    id: int
    meal_plan_id: int | None = None
    recipe_id: int | None = None
    rating_tag: str
    actual_minutes: int | None = None
    note: str | None = None
    created_at: datetime


class AnalyticsEventIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64)
    event_name: str = Field(..., min_length=1, max_length=48)
    event_props: dict[str, Any] = Field(default_factory=dict)


class AnalyticsBatchRequest(BaseModel):
    events: list[AnalyticsEventIn] = Field(..., min_length=1, max_length=50)
