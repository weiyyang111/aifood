"""Business snapshot, cooking schedule, feedback, fridge, and analytics ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import BigIntArray, BigIntPK, JSONBType


class MealPlan(Base):
    """Saved 3-plan or scene recommendation snapshot."""

    __tablename__ = "meal_plans"
    __table_args__ = (
        CheckConstraint(
            "source_entry IN ('have_ingredients', 'today_what', 'weekly_plan')",
            name="ck_meal_plans_source",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source_entry: Mapped[str] = mapped_column(String(24), nullable=False)
    input_ingredient_ids: Mapped[list[int]] = mapped_column(BigIntArray, nullable=False, default=list)
    constraints_json: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    plans_payload: Mapped[dict | list] = mapped_column(JSONBType, nullable=False)
    is_degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class CookingSchedule(Base):
    """Validated conflict-free parallel cooking timeline."""

    __tablename__ = "cooking_schedules"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    meal_plan_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("meal_plans.id", ondelete="SET NULL"), nullable=True
    )
    recipe_ids: Mapped[list[int]] = mapped_column(BigIntArray, nullable=False)
    appliance_config: Mapped[dict] = mapped_column(JSONBType, nullable=False)
    serial_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    parallel_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    timeline_steps: Mapped[list[dict]] = mapped_column(JSONBType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserFavorite(Base):
    """User favorites for recipes, science articles, and meal plans."""

    __tablename__ = "user_favorites"
    __table_args__ = (
        CheckConstraint("target_type IN ('recipe', 'science_article', 'meal_plan')", name="ck_fav_target"),
        UniqueConstraint("user_id", "target_type", "target_id", name="uq_user_favorite"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class CookingFeedback(Base):
    """Post-cooking feedback loop."""

    __tablename__ = "cooking_feedbacks"
    __table_args__ = (
        CheckConstraint(
            "rating_tag IN ('loved', 'okay', 'disliked', 'too_complex', 'too_expensive', 'too_slow', 'make_again')",
            name="ck_feedback_rating",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    family_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("families.id", ondelete="SET NULL"), nullable=True
    )
    meal_plan_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("meal_plans.id", ondelete="SET NULL"), nullable=True
    )
    recipe_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True
    )
    rating_tag: Mapped[str] = mapped_column(String(24), nullable=False)
    actual_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class FridgeItem(Base):
    """Phase 2 reserved fridge inventory."""

    __tablename__ = "fridge_items"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    family_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("families.id", ondelete="SET NULL"), nullable=True
    )
    ingredient_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="SET NULL"), nullable=True
    )
    custom_name: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity_level: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    quantity_text: Mapped[str | None] = mapped_column(String(32), nullable=True)
    storage_zone: Mapped[str] = mapped_column(String(16), nullable=False, default="fridge")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    estimated_expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class AnalyticsEvent(Base):
    """Funnel and AI-layer analytics events."""

    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_name: Mapped[str] = mapped_column(String(48), nullable=False)
    event_props: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
