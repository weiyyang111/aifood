"""Unit and integration tests for allergen hard-exclusion, L1 recall, and LLM degradation."""

from __future__ import annotations

from httpx import AsyncClient
import pytest
from sqlalchemy import select

import app.core.database as db_mod
from app.models.knowledge import Ingredient
from app.services.rule_engine.recipe_matcher import recall_candidates


@pytest.mark.asyncio
async def test_allergen_conflict_blocked_42201(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    """Selecting an ingredient matching user's allergen must return HTTP 422 code=42201."""
    async with db_mod.AsyncSessionLocal() as session:
        peanut = await session.scalar(select(Ingredient).where(Ingredient.allergen_tag == "peanut"))
        assert peanut is not None

    pref_resp = await client.put(
        "/api/v1/users/me/preferences",
        json={"allergen_tags": ["peanut"]},
        headers=auth_headers,
    )
    assert pref_resp.status_code == 200

    rec_resp = await client.post(
        "/api/v1/meals/recommend-by-ingredients",
        json={"ingredient_ids": [peanut.id], "servings": 2},
        headers=auth_headers,
    )
    assert rec_resp.status_code == 422
    body = rec_resp.json()
    assert body["code"] == 42201
    assert "peanut" in body["data"]["allergens"]


@pytest.mark.asyncio
async def test_l1_recall_excludes_shellfish_and_egg(seeded_test_db: str) -> None:
    """Recalled recipes must contain zero overlap with user's allergen tags."""
    async with db_mod.AsyncSessionLocal() as session:
        names = ["西红柿", "土豆", "青椒", "猪里脊", "嫩豆腐"]
        ings = list((await session.scalars(select(Ingredient).where(Ingredient.name.in_(names)))).all())
        ing_ids = [i.id for i in ings]

        candidates = await recall_candidates(
            session,
            user_ingredient_ids=ing_ids,
            allergens={"shellfish", "egg"},
            max_minutes=45,
            stove_count=2,
        )
        assert len(candidates) > 0
        for cand in candidates:
            tags = set(cand.recipe.allergen_tags or [])
            assert not (tags & {"shellfish", "egg"})


@pytest.mark.asyncio
async def test_llm_degradation_preserves_quota(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    """When LLM is unconfigured/times out, recommend returns degraded=True and deducts 0 quota."""
    async with db_mod.AsyncSessionLocal() as session:
        names = ["西红柿", "鸡蛋", "青椒", "猪里脊"]
        ings = list((await session.scalars(select(Ingredient).where(Ingredient.name.in_(names)))).all())
        ing_ids = [i.id for i in ings]

    resp = await client.post(
        "/api/v1/meals/recommend-by-ingredients",
        json={"ingredient_ids": ing_ids, "servings": 2, "stove_count": 2},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["degraded"] is True
    assert data["meal_plan_id"] > 0
    assert data["quota_remaining"] == 3  # Unchanged for degraded fallback
    assert len(data["plans"]) == 3
    assert data["plans"][0]["plan_key"] == "direct_make"
    assert data["plans"][0]["extra_ingredients_needed"] == []
