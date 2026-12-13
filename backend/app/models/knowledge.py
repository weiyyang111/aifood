"""Eight core knowledge-base ORM models (Chapter 4 Section 2)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import BigIntArray, BigIntPK, JSONBType, StringArray


class Ingredient(Base):
    """10-dimension structured ingredient knowledge base."""

    __tablename__ = "ingredients"
    __table_args__ = (
        CheckConstraint(
            "category IN ('vegetable','meat','seafood','egg_dairy','soy','mushroom','staple','seasoning','fruit')",
            name="ck_ingredients_category",
        ),
        CheckConstraint("review_status IN ('draft', 'approved', 'archived')", name="ck_ingredients_status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    aliases: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    pinyin_abbr: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    is_common_pantry: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_quick_pill: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allergen_tag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    avg_price_per_500g: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)

    characteristics: Mapped[str | None] = mapped_column(Text, nullable=True)
    selection_tips: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_guide: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    prep_guide: Mapped[str | None] = mapped_column(Text, nullable=True)
    cooking_science: Mapped[str | None] = mapped_column(Text, nullable=True)
    common_pitfalls: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_sources: Mapped[list[dict]] = mapped_column(JSONBType, nullable=False, default=list)
    recommended_methods: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Recipe(Base):
    """Structured recipe model including parallelizable `steps_json`."""

    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint(
            "dish_role IN ('meat_main', 'veg_side', 'soup', 'staple', 'cold_dish')",
            name="ck_recipes_dish_role",
        ),
        CheckConstraint("base_servings BETWEEN 1 AND 8", name="ck_recipes_servings"),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_recipes_difficulty"),
        CheckConstraint("spice_level BETWEEN 0 AND 3", name="ck_recipes_spice"),
        CheckConstraint("review_status IN ('draft', 'approved', 'archived')", name="ck_recipes_status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    subtitle: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cuisine_type: Mapped[str | None] = mapped_column(String(32), default="家常菜")
    dish_role: Mapped[str] = mapped_column(String(16), nullable=False, default="meat_main")
    base_servings: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    prep_time_min: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=10)
    cook_time_min: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=15)
    total_time_min: Mapped[int] = mapped_column(
        SmallInteger,
        Computed("prep_time_min + cook_time_min", persisted=True),
    )
    difficulty: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    estimated_cost_yuan: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), default=Decimal("15.00"))
    spice_level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    taste_tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    scene_tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    required_appliances: Mapped[list[str]] = mapped_column(
        StringArray, nullable=False, default=lambda: ["stove"]
    )
    allergen_tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    steps_json: Mapped[list[dict]] = mapped_column(JSONBType, nullable=False)
    seasoning_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    success_keys: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    pitfalls: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    pairing_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    family_adapt_tips: Mapped[dict | None] = mapped_column(JSONBType, nullable=True, default=dict)
    cover_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    recipe_ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient",
        back_populates="recipe",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RecipeIngredient(Base):
    """Many-to-many join between recipes and normalized ingredients."""

    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("role IN ('main', 'sub', 'seasoning')", name="ck_ri_role"),
        UniqueConstraint("recipe_id", "ingredient_id", "role", name="uq_recipe_ingredient_role"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    ingredient_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_value: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    amount_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    amount_text: Mapped[str] = mapped_column(String(32), nullable=False)
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    recipe: Mapped[Recipe] = relationship("Recipe", back_populates="recipe_ingredients")
    ingredient: Mapped[Ingredient] = relationship("Ingredient", lazy="joined")


class IngredientPairing(Base):
    """Canonical ordered (a_id < b_id) pairing synergy knowledge."""

    __tablename__ = "ingredient_pairings"
    __table_args__ = (
        CheckConstraint("pairing_score BETWEEN 1 AND 100", name="ck_pairings_score"),
        CheckConstraint(
            "synergy_type IN ('flavor', 'texture', 'nutrition', 'color', 'caution')",
            name="ck_pairings_synergy",
        ),
        CheckConstraint("ingredient_a_id < ingredient_b_id", name="ck_pairings_order"),
        UniqueConstraint("ingredient_a_id", "ingredient_b_id", name="uq_pairings_ab"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    ingredient_a_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False
    )
    ingredient_b_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False
    )
    pairing_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=80)
    synergy_type: Mapped[str] = mapped_column(String(32), nullable=False, default="flavor")
    reason_summary: Mapped[str] = mapped_column(Text, nullable=False)
    science_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    suitable_methods: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")


class IngredientSubstitution(Base):
    """Missing ingredient substitution guidance."""

    __tablename__ = "ingredient_substitutions"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    original_ingredient_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False
    )
    substitute_ingredient_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ingredients.id", ondelete="SET NULL"), nullable=True
    )
    substitute_name_fallback: Mapped[str | None] = mapped_column(String(64), nullable=True)
    applicable_context: Mapped[str] = mapped_column(String(64), nullable=False, default="通用")
    ratio_hint: Mapped[str] = mapped_column(String(64), nullable=False)
    flavor_impact: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ScienceArticle(Base):
    """7-section kitchen science, myth, and food-safety articles."""

    __tablename__ = "science_articles"
    __table_args__ = (
        CheckConstraint(
            "library_type IN ('cooking_science', 'pairing_science', 'ingredient_science', 'kitchen_myth', 'storage_safety', 'kitchen_lab')",
            name="ck_science_library_type",
        ),
        CheckConstraint("safety_level IN ('normal', 'food_safety_critical')", name="ck_science_safety_level"),
        CheckConstraint("review_status IN ('draft', 'approved', 'archived')", name="ck_science_review_status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    library_type: Mapped[str] = mapped_column(String(24), nullable=False)
    one_line_conclusion: Mapped[str] = mapped_column(String(200), nullable=False)
    comparison_media: Mapped[list[dict] | None] = mapped_column(JSONBType, nullable=True, default=list)
    scientific_principle: Mapped[str] = mapped_column(Text, nullable=False)
    correct_method: Mapped[str] = mapped_column(Text, nullable=False)
    exceptions_and_limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_ingredient_ids: Mapped[list[int]] = mapped_column(BigIntArray, nullable=False, default=list)
    related_recipe_ids: Mapped[list[int]] = mapped_column(BigIntArray, nullable=False, default=list)
    source_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    safety_level: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SeasoningFormula(Base):
    """Standard sauce, marinade, and steamed-egg calculator formulas."""

    __tablename__ = "seasoning_formulas"
    __table_args__ = (
        CheckConstraint("category IN ('sauce', 'marinade', 'steamed_egg')", name="ck_formula_category"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    formula_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    base_weight_g: Mapped[int] = mapped_column(Integer, nullable=False, default=250)
    items_json: Mapped[list[dict]] = mapped_column(JSONBType, nullable=False)
    usage_tips: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")


class KnowledgeChunk(Base):
    """RAG retrieval knowledge chunk (vector(1024) on PostgreSQL, JSON list fallback on SQLite)."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('ingredient', 'recipe', 'science_article', 'pairing', 'food_safety')",
            name="ck_kc_source_type",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONBType, nullable=False, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(JSONBType, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
