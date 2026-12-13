"""Authentication, user profile, preferences, and quota schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class WxLoginRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)
    avatar_url: str | None = None


class QuotaRemainingOut(BaseModel):
    ai_meal_recommend: int | None
    cooking_schedule: int | None
    rag_ask: int | None


class UserProfileOut(BaseModel):
    id: int
    nickname: str
    membership_tier: str
    default_servings: int
    default_stove_count: int
    has_rice_cooker: bool
    allergen_tags: list[str]
    disliked_ingredients: list[int] = Field(default_factory=list)


class WxLoginResponseData(BaseModel):
    access_token: str
    expires_in: int
    is_new_user: bool
    user: UserProfileOut
    daily_quota_remaining: QuotaRemainingOut


class UpdatePreferencesRequest(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    default_servings: int | None = Field(default=None, ge=1, le=12)
    default_stove_count: int | None = Field(default=None, ge=1, le=2)
    has_rice_cooker: bool | None = None
    allergen_tags: list[str] | None = None
    disliked_ingredients: list[int] | None = None
