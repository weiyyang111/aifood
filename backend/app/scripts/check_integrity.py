"""Database integrity, allergen consistency, and food-safety gate verification script."""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
import app.core.database as db_mod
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

VALID_RESOURCE_TYPES = {"prep", "stove", "rice_cooker", "steamer"}


async def verify_database_integrity(session: AsyncSession) -> list[str]:
    """Run all automated schema, allergen, step-duration, and safety-gate assertions."""
    errors: list[str] = []

    counts = {
        "ingredients": int((await session.scalar(select(func.count(Ingredient.id)))) or 0),
        "recipes": int((await session.scalar(select(func.count(Recipe.id)))) or 0),
        "pairings": int((await session.scalar(select(func.count(IngredientPairing.id)))) or 0),
        "substitutions": int((await session.scalar(select(func.count(IngredientSubstitution.id)))) or 0),
        "science_articles": int((await session.scalar(select(func.count(ScienceArticle.id)))) or 0),
        "seasoning_formulas": int((await session.scalar(select(func.count(SeasoningFormula.id)))) or 0),
    }

    expected = {
        "ingredients": 100,
        "recipes": 200,
        "pairings": 300,
        "substitutions": 80,
        "science_articles": 50,
        "seasoning_formulas": 15,
    }
    for k, exp in expected.items():
        if counts[k] != exp:
            errors.append(f"Table '{k}' count mismatch: expected {exp}, got {counts[k]}")

    # Check recipes steps_json durations, resource_type, and allergen_tags consistency
    recipes = list(
        (
            await session.scalars(
                select(Recipe).options(
                    selectinload(Recipe.recipe_ingredients).selectinload(RecipeIngredient.ingredient)
                )
            )
        ).all()
    )
    for r in recipes:
        steps = r.steps_json or []
        step_sum = sum(int(st.get("duration_min", 0)) for st in steps)
        declared = int(r.prep_time_min) + int(r.cook_time_min)
        if abs(step_sum - declared) > 2:
            errors.append(f"Recipe '{r.title}' duration mismatch: steps={step_sum} vs declared={declared}")

        for st in steps:
            if st.get("resource_type") not in VALID_RESOURCE_TYPES:
                errors.append(f"Recipe '{r.title}' invalid resource_type: {st.get('resource_type')}")

        expected_allergens = sorted(
            {
                ri.ingredient.allergen_tag
                for ri in r.recipe_ingredients
                if ri.ingredient and ri.ingredient.allergen_tag
            }
        )
        actual_allergens = sorted(r.allergen_tags or [])
        if actual_allergens != expected_allergens:
            errors.append(
                f"Recipe '{r.title}' allergen_tags mismatch: actual={actual_allergens} vs expected={expected_allergens}"
            )

    # Check food_safety_critical articles gate: approved items MUST carry a non-empty reviewer signature
    bad_safety = list(
        (
            await session.scalars(
                select(ScienceArticle).where(
                    ScienceArticle.safety_level == "food_safety_critical",
                    ScienceArticle.review_status == "approved",
                    or_(
                        ScienceArticle.reviewed_by.is_(None),
                        func.trim(ScienceArticle.reviewed_by) == "",
                    ),
                )
            )
        ).all()
    )
    for art in bad_safety:
        errors.append(f"Food-safety article approved without reviewed_by: {art.title}")

    total_critical = int(
        (
            await session.scalar(
                select(func.count(ScienceArticle.id)).where(
                    ScienceArticle.safety_level == "food_safety_critical",
                )
            )
        )
        or 0
    )
    if total_critical < 8:
        errors.append(f"Expected >= 8 food_safety_critical articles, found {total_critical}")

    # Ensure zero draft science articles leaked into knowledge_chunks
    draft_ids = set(
        (
            await session.scalars(
                select(ScienceArticle.id).where(ScienceArticle.review_status != "approved")
            )
        ).all()
    )
    if draft_ids:
        leaked = list(
            (
                await session.scalars(
                    select(KnowledgeChunk).where(
                        KnowledgeChunk.source_type == "science_article",
                        KnowledgeChunk.source_id.in_(draft_ids),
                    )
                )
            ).all()
        )
        if leaked:
            errors.append(f"Draft science articles leaked into knowledge_chunks: {[c.source_id for c in leaked]}")

    return errors


async def _run_cli(database_url: str) -> int:
    if database_url != settings.DATABASE_URL:
        db_mod.configure_database(database_url)
    async with db_mod.AsyncSessionLocal() as session:
        errors = await verify_database_integrity(session)
    if errors:
        print(f"[INTEGRITY FAIL] {len(errors)} errors:")
        for e in errors[:20]:
            print(f"  - {e}")
        return 1
    print("[INTEGRITY PASS] All counts, allergen tags, recipe steps, and food-safety gates verified.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="检查「食知方」数据库知识库完整性与食安红线")
    parser.add_argument("--database-url", type=str, default=settings.DATABASE_URL)
    args = parser.parse_args()
    sys.exit(asyncio.run(_run_cli(args.database_url)))


if __name__ == "__main__":
    main()
