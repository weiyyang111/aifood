"""User, family, and quota ORM models (Chapter 4 Section 1)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import BigIntArray, BigIntPK, JSONBType, StringArray


class User(Base):
    """Registered WeChat user and personal diet/appliance preferences."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("membership_tier IN ('free', 'pro', 'family')", name="ck_users_tier"),
        CheckConstraint("default_servings BETWEEN 1 AND 12", name="ck_users_servings"),
        CheckConstraint("default_stove_count IN (1, 2)", name="ck_users_stove_count"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    wx_openid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    wx_unionid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False, default="厨房新朋友")
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    membership_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="free")
    membership_expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_servings: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    default_stove_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    has_rice_cooker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allergen_tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    disliked_ingredients: Mapped[list[int]] = mapped_column(BigIntArray, nullable=False, default=list)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Family(Base):
    """Phase 3 reserved family kitchen profile."""

    __tablename__ = "families"
    __table_args__ = (
        CheckConstraint("cooking_skill_level IN ('beginner', 'home_cook', 'advanced')", name="ck_families_skill"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    family_name: Mapped[str] = mapped_column(String(64), nullable=False, default="我的家庭厨房")
    city_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    monthly_budget_yuan: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cooking_skill_level: Mapped[str] = mapped_column(String(16), nullable=False, default="beginner")
    kitchen_appliances: Mapped[dict] = mapped_column(
        JSONBType,
        nullable=False,
        default=lambda: {"stove_count": 2, "rice_cooker": True, "microwave": False, "oven": False},
    )
    pantry_seasonings: Mapped[list[str]] = mapped_column(
        StringArray, nullable=False, default=lambda: ["盐", "生抽", "食用油", "葱", "姜", "蒜"]
    )
    diet_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="daily_family")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FamilyMember(Base):
    """Phase 3 reserved member profile inside a family."""

    __tablename__ = "family_members"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("families.id", ondelete="CASCADE"), nullable=False)
    relation_label: Mapped[str] = mapped_column(String(32), nullable=False)
    age_group: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_minor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    spice_tolerance: Mapped[str] = mapped_column(String(16), nullable=False, default="mild")
    texture_preference: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    allergen_tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    disliked_foods: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    favorite_foods: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    diet_goal: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UserQuotaLog(Base):
    """Daily AI quota & token cost ledger (degraded runs never consume quota)."""

    __tablename__ = "user_quota_logs"
    __table_args__ = (
        CheckConstraint(
            "quota_type IN ('ai_meal_recommend', 'cooking_schedule', 'rag_ask', 'photo_recognize')",
            name="ck_quota_type",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quota_type: Mapped[str] = mapped_column(String(32), nullable=False)
    used_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    tokens_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_output: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_fen: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0"))
    is_degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
