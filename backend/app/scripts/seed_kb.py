"""Idempotent seed data importer for 「食知方」 knowledge base (745 JSON records)."""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import json
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import BACKEND_ROOT, settings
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

DEFAULT_SEED_DIR = BACKEND_ROOT.parent / "seed_data"


def _load_json(seed_dir: Path, filename: str) -> list[dict]:
    path = seed_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Seed file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


async def seed_database(
    session: AsyncSession,
    seed_dir: Path = DEFAULT_SEED_DIR,
) -> dict[str, int]:
    """Idempotently import all 6 seed JSON files and generate approved RAG chunks."""
    # 1. Ingredients (100)
    ing_rows = _load_json(seed_dir, "ingredients_seed.json")
    existing_ings = {
        ing.name: ing for ing in (await session.scalars(select(Ingredient))).all()
    }
    for row in ing_rows:
        ing = existing_ings.get(row["name"])
        price = Decimal(str(row["avg_price_per_500g"])) if row.get("avg_price_per_500g") is not None else None
        if ing is None:
            ing = Ingredient(
                name=row["name"],
                aliases=row.get("aliases", []),
                pinyin_abbr=row.get("pinyin_abbr"),
                category=row["category"],
                is_common_pantry=bool(row.get("is_common_pantry", False)),
                is_quick_pill=bool(row.get("is_quick_pill", False)),
                allergen_tag=row.get("allergen_tag"),
                avg_price_per_500g=price,
                characteristics=row.get("characteristics"),
                selection_tips=row.get("selection_tips"),
                storage_guide=row.get("storage_guide") or {},
                prep_guide=row.get("prep_guide"),
                cooking_science=row.get("cooking_science"),
                common_pitfalls=row.get("common_pitfalls"),
                safety_notes=row.get("safety_notes"),
                evidence_sources=row.get("evidence_sources") or [],
                recommended_methods=row.get("recommended_methods") or [],
                review_status=row.get("review_status", "approved"),
            )
            session.add(ing)
            existing_ings[ing.name] = ing
        else:
            ing.aliases = row.get("aliases", [])
            ing.pinyin_abbr = row.get("pinyin_abbr")
            ing.category = row["category"]
            ing.is_common_pantry = bool(row.get("is_common_pantry", False))
            ing.is_quick_pill = bool(row.get("is_quick_pill", False))
            ing.allergen_tag = row.get("allergen_tag")
            ing.avg_price_per_500g = price
            ing.characteristics = row.get("characteristics")
            ing.selection_tips = row.get("selection_tips")
            ing.storage_guide = row.get("storage_guide") or {}
            ing.prep_guide = row.get("prep_guide")
            ing.cooking_science = row.get("cooking_science")
            ing.common_pitfalls = row.get("common_pitfalls")
            seed_safety = row.get("safety_notes")
            if seed_safety:
                ing.safety_notes = seed_safety
            elif not (ing.safety_notes or "").startswith("【国标/食安提示】"):
                ing.safety_notes = seed_safety
            seed_sources = list(row.get("evidence_sources") or [])
            preserved_cn_sources = [
                src
                for src in (ing.evidence_sources or [])
                if isinstance(src, dict) and str(src.get("external_id", "")).startswith("cn_supp_")
            ]
            ing.evidence_sources = seed_sources + preserved_cn_sources
            ing.recommended_methods = row.get("recommended_methods") or []
            ing.review_status = row.get("review_status", "approved")
    await session.flush()

    # 2. Recipes + recipe_ingredients (200)
    recipe_rows = _load_json(seed_dir, "recipes_seed.json")
    existing_recipes = {
        rec.title: rec for rec in (await session.scalars(select(Recipe))).all()
    }
    for row in recipe_rows:
        rec = existing_recipes.get(row["title"])
        cost = Decimal(str(row["estimated_cost_yuan"])) if row.get("estimated_cost_yuan") is not None else None
        if rec is None:
            rec = Recipe(
                title=row["title"],
                subtitle=row.get("subtitle"),
                cuisine_type=row.get("cuisine_type", "家常菜"),
                dish_role=row["dish_role"],
                base_servings=int(row.get("base_servings", 2)),
                prep_time_min=int(row["prep_time_min"]),
                cook_time_min=int(row["cook_time_min"]),
                difficulty=int(row.get("difficulty", 1)),
                estimated_cost_yuan=cost,
                spice_level=int(row.get("spice_level", 0)),
                taste_tags=row.get("taste_tags", []),
                scene_tags=row.get("scene_tags", []),
                required_appliances=row.get("required_appliances", ["stove"]),
                allergen_tags=row.get("allergen_tags", []),
                steps_json=row["steps_json"],
                seasoning_summary=row.get("seasoning_summary"),
                success_keys=row.get("success_keys", []),
                pitfalls=row.get("pitfalls", []),
                pairing_explanation=row.get("pairing_explanation"),
                review_status=row.get("review_status", "approved"),
            )
            session.add(rec)
            await session.flush()
            existing_recipes[rec.title] = rec
        else:
            rec.subtitle = row.get("subtitle")
            rec.cuisine_type = row.get("cuisine_type", "家常菜")
            rec.dish_role = row["dish_role"]
            rec.base_servings = int(row.get("base_servings", 2))
            rec.prep_time_min = int(row["prep_time_min"])
            rec.cook_time_min = int(row["cook_time_min"])
            rec.difficulty = int(row.get("difficulty", 1))
            rec.estimated_cost_yuan = cost
            rec.spice_level = int(row.get("spice_level", 0))
            rec.taste_tags = row.get("taste_tags", [])
            rec.scene_tags = row.get("scene_tags", [])
            rec.required_appliances = row.get("required_appliances", ["stove"])
            rec.allergen_tags = row.get("allergen_tags", [])
            rec.steps_json = row["steps_json"]
            rec.seasoning_summary = row.get("seasoning_summary")
            rec.success_keys = row.get("success_keys", [])
            rec.pitfalls = row.get("pitfalls", [])
            rec.pairing_explanation = row.get("pairing_explanation")
            rec.review_status = row.get("review_status", "approved")
            await session.execute(
                delete(RecipeIngredient).where(RecipeIngredient.recipe_id == rec.id)
            )

        for item in row.get("ingredients", []):
            ing_obj = existing_ings[item["name"]]
            amt_val = Decimal(str(item["amount_value"])) if item.get("amount_value") is not None else None
            session.add(
                RecipeIngredient(
                    recipe_id=rec.id,
                    ingredient_id=ing_obj.id,
                    role=item["role"],
                    amount_value=amt_val,
                    amount_unit=item.get("amount_unit"),
                    amount_text=str(item["amount_text"])[:32],
                    is_optional=bool(item.get("is_optional", False)),
                )
            )
    await session.flush()

    # 3. Ingredient Pairings (300)
    pairing_rows = _load_json(seed_dir, "pairings_seed.json")
    existing_pairs = {
        (p.ingredient_a_id, p.ingredient_b_id): p
        for p in (await session.scalars(select(IngredientPairing))).all()
    }
    for row in pairing_rows:
        id_a = existing_ings[row["ingredient_a"]].id
        id_b = existing_ings[row["ingredient_b"]].id
        a_id, b_id = (id_a, id_b) if id_a < id_b else (id_b, id_a)
        pair = existing_pairs.get((a_id, b_id))
        if pair is None:
            pair = IngredientPairing(
                ingredient_a_id=a_id,
                ingredient_b_id=b_id,
                pairing_score=int(row.get("pairing_score", 80)),
                synergy_type=row.get("synergy_type", "flavor"),
                reason_summary=row["reason_summary"],
                science_basis=row.get("science_basis"),
                suitable_methods=row.get("suitable_methods", []),
                review_status=row.get("review_status", "approved"),
            )
            session.add(pair)
            existing_pairs[(a_id, b_id)] = pair
        else:
            pair.pairing_score = int(row.get("pairing_score", 80))
            pair.synergy_type = row.get("synergy_type", "flavor")
            pair.reason_summary = row["reason_summary"]
            pair.science_basis = row.get("science_basis")
            pair.suitable_methods = row.get("suitable_methods", [])
            pair.review_status = row.get("review_status", "approved")

    # 4. Ingredient Substitutions (80)
    sub_rows = _load_json(seed_dir, "substitutions_seed.json")
    existing_subs = {
        (
            s.original_ingredient_id,
            s.substitute_ingredient_id,
            s.substitute_name_fallback or "",
            s.applicable_context,
        ): s
        for s in (await session.scalars(select(IngredientSubstitution))).all()
    }
    for row in sub_rows:
        orig_id = existing_ings[row["original_ingredient"]].id
        sub_name = row.get("substitute_ingredient")
        sub_id = existing_ings[sub_name].id if sub_name else None
        fallback = row.get("substitute_name_fallback")
        ctx = row.get("applicable_context", "通用")
        key = (orig_id, sub_id, fallback or "", ctx)
        sub_obj = existing_subs.get(key)
        if sub_obj is None:
            sub_obj = IngredientSubstitution(
                original_ingredient_id=orig_id,
                substitute_ingredient_id=sub_id,
                substitute_name_fallback=fallback,
                applicable_context=ctx,
                ratio_hint=row["ratio_hint"],
                flavor_impact=row["flavor_impact"],
                review_status="approved",
            )
            session.add(sub_obj)
            existing_subs[key] = sub_obj
        else:
            sub_obj.ratio_hint = row["ratio_hint"]
            sub_obj.flavor_impact = row["flavor_impact"]

    # 5. Science Articles (50; preserve draft status for food_safety_critical!)
    article_rows = _load_json(seed_dir, "science_articles_seed.json")
    existing_articles = {
        art.title: art for art in (await session.scalars(select(ScienceArticle))).all()
    }
    for row in article_rows:
        rel_ing_ids = [existing_ings[name].id for name in row.get("related_ingredients", []) if name in existing_ings]
        rel_rec_ids = [existing_recipes[t].id for t in row.get("related_recipes", []) if t in existing_recipes]
        status = row.get("review_status", "draft")
        if row.get("safety_level") == "food_safety_critical" and not row.get("reviewed_by"):
            status = "draft"

        art = existing_articles.get(row["title"])
        if art is None:
            art = ScienceArticle(
                title=row["title"],
                library_type=row["library_type"],
                one_line_conclusion=row["one_line_conclusion"],
                comparison_media=row.get("comparison_media") or [],
                scientific_principle=row["scientific_principle"],
                correct_method=row["correct_method"],
                exceptions_and_limits=row.get("exceptions_and_limits"),
                related_ingredient_ids=rel_ing_ids,
                related_recipe_ids=rel_rec_ids,
                source_reference=row.get("source_reference"),
                safety_level=row.get("safety_level", "normal"),
                review_status=status,
                reviewed_by="科学食研室" if status == "approved" else None,
            )
            session.add(art)
            existing_articles[art.title] = art
        else:
            art.library_type = row["library_type"]
            art.one_line_conclusion = row["one_line_conclusion"]
            art.scientific_principle = row["scientific_principle"]
            art.correct_method = row["correct_method"]
            art.exceptions_and_limits = row.get("exceptions_and_limits")
            art.related_ingredient_ids = rel_ing_ids
            art.related_recipe_ids = rel_rec_ids
            art.source_reference = row.get("source_reference")
            art.safety_level = row.get("safety_level", "normal")
            art.review_status = status
            art.reviewed_by = "科学食研室" if status == "approved" else None
    await session.flush()

    # 6. Seasoning Formulas (15)
    formula_rows = _load_json(seed_dir, "seasoning_formulas_seed.json")
    existing_formulas = {
        fm.formula_code: fm for fm in (await session.scalars(select(SeasoningFormula))).all()
    }
    for row in formula_rows:
        fm = existing_formulas.get(row["formula_code"])
        if fm is None:
            fm = SeasoningFormula(
                formula_code=row["formula_code"],
                title=row["title"],
                category=row["category"],
                base_weight_g=int(row.get("base_weight_g", 250)),
                items_json=row["items_json"],
                usage_tips=row.get("usage_tips"),
                review_status=row.get("review_status", "approved"),
            )
            session.add(fm)
            existing_formulas[fm.formula_code] = fm
        else:
            fm.title = row["title"]
            fm.category = row["category"]
            fm.base_weight_g = int(row.get("base_weight_g", 250))
            fm.items_json = row["items_json"]
            fm.usage_tips = row.get("usage_tips")
            fm.review_status = row.get("review_status", "approved")

    # 7. Populate KnowledgeChunks from APPROVED science_articles and ingredients only
    existing_chunks = {
        (kc.source_type, kc.source_id): kc
        for kc in (await session.scalars(select(KnowledgeChunk))).all()
        if (kc.metadata_json or {}).get("origin") != "cn_supplement"
    }
    is_postgres = session.bind is not None and session.bind.dialect.name == "postgresql"
    zero_vec_literal = "[" + ",".join(["0"] * 1024) + "]"

    async def _upsert_chunk(
        source_type: str,
        source_id: int,
        title: str,
        chunk_text: str,
        metadata: dict,
    ) -> None:
        key = (source_type, source_id)
        if key in existing_chunks:
            existing_chunks[key].title = title[:160]
            existing_chunks[key].chunk_text = chunk_text
            existing_chunks[key].metadata_json = metadata
            existing_chunks[key].review_status = "approved"
            return

        if is_postgres:
            await session.execute(
                text(
                    """
                    INSERT INTO knowledge_chunks (
                        source_type, source_id, title, chunk_text, metadata, embedding, review_status
                    ) VALUES (
                        :source_type, :source_id, :title, :chunk_text, CAST(:metadata AS jsonb), CAST(:embedding AS vector), 'approved'
                    )
                    """
                ),
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "title": title[:160],
                    "chunk_text": chunk_text,
                    "metadata": json.dumps(metadata, ensure_ascii=False),
                    "embedding": zero_vec_literal,
                },
            )
        else:
            session.add(
                KnowledgeChunk(
                    source_type=source_type,
                    source_id=source_id,
                    title=title[:160],
                    chunk_text=chunk_text,
                    metadata_json=metadata,
                    embedding=None,
                    review_status="approved",
                )
            )

    for art in existing_articles.values():
        if art.review_status != "approved":
            continue
        chunk_body = f"{art.one_line_conclusion}\n{art.scientific_principle}\n{art.correct_method}"
        await _upsert_chunk(
            "science_article",
            art.id,
            art.title[:160],
            chunk_body,
            {"library_type": art.library_type},
        )

    for ing in existing_ings.values():
        if ing.review_status != "approved":
            continue
        chunk_body = f"{ing.characteristics or ''} {ing.cooking_science or ''} {ing.prep_guide or ''}".strip()
        if not chunk_body:
            continue
        await _upsert_chunk(
            "ingredient",
            ing.id,
            f"{ing.name} · 食材与烹饪科学",
            chunk_body,
            {"category": ing.category},
        )

    await session.commit()
    return {
        "ingredients": len(existing_ings),
        "recipes": len(existing_recipes),
        "pairings": len(existing_pairs),
        "substitutions": len(existing_subs),
        "science_articles": len(existing_articles),
        "seasoning_formulas": len(existing_formulas),
    }


async def _run_cli(seed_dir: Path, database_url: str) -> None:
    if database_url != settings.DATABASE_URL:
        db_mod.configure_database(database_url)
    if database_url.startswith("sqlite"):
        await db_mod.init_models(db_mod.engine)

    async with db_mod.AsyncSessionLocal() as session:
        counts = await seed_database(session, seed_dir=seed_dir)
    print(f"[SEED OK] {counts}")


def main() -> None:
    parser = argparse.ArgumentParser(description="幂等导入「食知方」知识库种子数据")
    parser.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)
    parser.add_argument("--database-url", type=str, default=settings.DATABASE_URL)
    args = parser.parse_args()
    asyncio.run(_run_cli(args.seed_dir, args.database_url))


if __name__ == "__main__":
    main()
