"""Export all SQLAlchemy ORM models so metadata registers every table."""

from app.models.business import (
    AnalyticsEvent,
    CookingFeedback,
    CookingSchedule,
    FridgeItem,
    MealPlan,
    UserFavorite,
)
from app.models.knowledge import (
    Ingredient,
    IngredientPairing,
    IngredientSubstitution,
    KnowledgeChunk,
    Recipe,
    RecipeIngredient,
    ScienceArticle,
    SeasoningFormula,
)
from app.models.user import Family, FamilyMember, User, UserQuotaLog

__all__ = [
    "User",
    "Family",
    "FamilyMember",
    "UserQuotaLog",
    "Ingredient",
    "Recipe",
    "RecipeIngredient",
    "IngredientPairing",
    "IngredientSubstitution",
    "ScienceArticle",
    "SeasoningFormula",
    "KnowledgeChunk",
    "MealPlan",
    "CookingSchedule",
    "UserFavorite",
    "CookingFeedback",
    "FridgeItem",
    "AnalyticsEvent",
]
