"""End-to-end API suite covering all 17 MVP endpoints, safety gates, and quota exhaustion."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx import AsyncClient
import pytest
from sqlalchemy import select

import app.core.database as db_mod
from app.models.knowledge import Ingredient, Recipe, ScienceArticle


@pytest.mark.asyncio
async def test_full_mvp_api_e2e_flow(client: AsyncClient) -> None:
    # 1. Health check
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json()["data"]["status"] == "healthy"

    # 2. Login -> JWT + 3/3/5 quota
    login = await client.post("/api/v1/auth/wx-login", json={"code": f"e2e_{uuid4().hex[:8]}"})
    assert login.status_code == 200
    ldata = login.json()["data"]
    assert ldata["daily_quota_remaining"] == {
        "ai_meal_recommend": 3,
        "cooking_schedule": 3,
        "rag_ask": 5,
    }
    headers = {"Authorization": f"Bearer {ldata['access_token']}"}

    # 3. Update preferences
    upd = await client.put(
        "/api/v1/users/me/preferences",
        json={"default_servings": 3, "default_stove_count": 2, "allergen_tags": ["peanut"]},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["user"]["default_servings"] == 3

    # 4. Ingredient suggest (alias & pinyin) + detail
    sug_alias = await client.get("/api/v1/ingredients/suggest?q=洋芋")
    assert sug_alias.status_code == 200
    assert any(item["name"] == "土豆" for item in sug_alias.json()["data"]["items"])

    sug_pinyin = await client.get("/api/v1/ingredients/suggest?q=xhs")
    assert sug_pinyin.status_code == 200
    xhs = sug_pinyin.json()["data"]["items"][0]
    assert xhs["name"] == "西红柿"

    ing_detail = await client.get(f"/api/v1/ingredients/{xhs['id']}")
    assert ing_detail.status_code == 200
    assert ing_detail.json()["data"]["profile"]["cooking_science"]
    assert len(ing_detail.json()["data"]["top_pairings"]) > 0

    # 5. Scene recommendation + single dish swap
    scene_resp = await client.post(
        "/api/v1/meals/recommend-by-scene",
        json={"scene_code": "dinner_30m", "servings": 3},
        headers=headers,
    )
    assert scene_resp.status_code == 200
    scene_recipes = scene_resp.json()["data"]["recipes"]
    assert len(scene_recipes) >= 2
    first_rid = scene_recipes[0]["recipe_id"]

    swap_resp = await client.post(
        "/api/v1/meals/recommend-by-scene",
        json={
            "scene_code": "dinner_30m",
            "servings": 3,
            "replace_recipe_id": first_rid,
            "current_recipe_ids": [r["recipe_id"] for r in scene_recipes],
        },
        headers=headers,
    )
    assert swap_resp.status_code == 200
    swapped = swap_resp.json()["data"]["recipes"]
    assert len(swapped) == len(scene_recipes)
    assert swapped[1:] == scene_recipes[1:]

    # 6. Parallel cooking schedule from scene recipes
    sch_resp = await client.post(
        f"/api/v1/meals/{scene_resp.json()['data']['meal_plan_id']}/cooking-schedule",
        json={
            "plan_key": "direct_make",
            "recipe_ids": [r["recipe_id"] for r in scene_recipes[:3]],
            "appliances": {"stove_count": 2, "has_rice_cooker": True, "cook_rice": True},
        },
        headers=headers,
    )
    assert sch_resp.status_code == 200
    assert len(sch_resp.json()["data"]["timeline_steps"]) >= 3

    # 7. Recipe detail serving scaling (nonlinear 0.85 for seasoning)
    async with db_mod.AsyncSessionLocal() as session:
        rec = await session.scalar(select(Recipe).where(Recipe.title == "西红柿炒鸡蛋"))
        assert rec is not None
        liaojiu = await session.scalar(select(Ingredient).where(Ingredient.name == "料酒"))
        assert liaojiu is not None
        draft_safety = await session.scalar(
            select(ScienceArticle).where(
                ScienceArticle.safety_level == "food_safety_critical",
                ScienceArticle.review_status == "draft",
            )
        )
        assert draft_safety is not None

    rec_base = await client.get(f"/api/v1/recipes/{rec.id}?servings={rec.base_servings}")
    rec_double = await client.get(f"/api/v1/recipes/{rec.id}?servings={rec.base_servings * 2}")
    assert rec_base.status_code == 200 and rec_double.status_code == 200
    base_map = {i["name"]: i for i in rec_base.json()["data"]["ingredients"]}
    double_map = {i["name"]: i for i in rec_double.json()["data"]["ingredients"]}
    # Verify seasoning scales sub-linearly (< 2.0x)
    salt_base = base_map.get("盐")
    salt_double = double_map.get("盐")
    if salt_base and salt_double and salt_base["amount_value"]:
        assert salt_double["amount_value"] < salt_base["amount_value"] * 2.0

    # 8. Recipe 3-feature Q&A
    ask_why = await client.post(
        f"/api/v1/recipes/{rec.id}/ask",
        json={"action": "why_pairing"},
        headers=headers,
    )
    assert ask_why.status_code == 200
    assert ask_why.json()["data"]["source"] == "db"
    assert ask_why.json()["data"]["quota_deducted"] is False

    ask_miss = await client.post(
        f"/api/v1/recipes/{rec.id}/ask",
        json={"action": "missing_ingredient", "missing_ingredient_id": liaojiu.id},
        headers=headers,
    )
    assert ask_miss.status_code == 200
    assert ask_miss.json()["data"]["source"] == "db"
    assert len(ask_miss.json()["data"]["substitutions"]) >= 1

    ask_better = await client.post(
        f"/api/v1/recipes/{rec.id}/ask",
        json={"action": "how_better"},
        headers=headers,
    )
    assert ask_better.status_code == 200
    assert ask_better.json()["data"]["source"] == "rag_fallback"
    assert ask_better.json()["data"]["quota_deducted"] is False

    # 9. Science library hides 8 draft food safety articles (42 approved visible, direct draft -> 404)
    sci_list = await client.get("/api/v1/science/articles?page_size=100")
    assert sci_list.status_code == 200
    assert sci_list.json()["data"]["total"] == 42
    assert all(a["review_status"] == "approved" for a in sci_list.json()["data"]["items"])

    draft_fetch = await client.get(f"/api/v1/science/articles/{draft_safety.id}")
    assert draft_fetch.status_code == 404

    approved_id = sci_list.json()["data"]["items"][0]["id"]
    sci_detail = await client.get(f"/api/v1/science/articles/{approved_id}")
    assert sci_detail.status_code == 200
    assert sci_detail.json()["data"]["view_count"] >= 1

    # 10. Toolbox endpoints
    formulas = await client.get("/api/v1/tools/formulas")
    assert formulas.status_code == 200
    assert len(formulas.json()["data"]["items"]) == 15

    subs = await client.get("/api/v1/tools/substitutions?q=料酒")
    assert subs.status_code == 200
    assert len(subs.json()["data"]["items"]) >= 1

    # 11. Favorites, feedback & analytics
    fav_add = await client.post(
        "/api/v1/favorites",
        json={"target_type": "recipe", "target_id": rec.id},
        headers=headers,
    )
    assert fav_add.status_code == 200
    fav_list = await client.get("/api/v1/favorites", headers=headers)
    assert any(f["target_id"] == rec.id for f in fav_list.json()["data"]["items"])

    fb = await client.post(
        "/api/v1/feedbacks",
        json={"recipe_id": rec.id, "rating_tag": "loved", "actual_minutes": 14, "note": "酸甜刚好"},
        headers=headers,
    )
    assert fb.status_code == 200

    ev = await client.post(
        "/api/v1/analytics/events",
        json={"events": [{"session_id": "sess_1", "event_name": "app_launch", "event_props": {"tab": 1}}]},
        headers=headers,
    )
    assert ev.status_code == 200
    assert ev.json()["data"]["accepted"] == 1


@pytest.mark.asyncio
async def test_content_safety_and_quota_exhaustion(client: AsyncClient) -> None:
    login = await client.post("/api/v1/auth/wx-login", json={"code": f"quota_{uuid4().hex[:8]}"})
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    async with db_mod.AsyncSessionLocal() as session:
        rec = await session.scalar(select(Recipe).limit(1))
        ings = list((await session.scalars(select(Ingredient).where(Ingredient.name.in_(["西红柿", "鸡蛋"])))).all())
        assert rec is not None and len(ings) == 2

    # Content safety check returns 40003
    unsafe = await client.post(
        f"/api/v1/recipes/{rec.id}/ask",
        json={"action": "how_better", "user_question": "这个菜是不是降糖神药能包治百病？"},
        headers=headers,
    )
    assert unsafe.status_code == 400
    assert unsafe.json()["code"] == 40003

    # Simulate live non-degraded LLM responses to verify cache-hit and quota exhaustion (3/day for free)
    async def _fake_llm(*args, **kwargs):
        return (
            {
                "plans": [
                    {
                        "plan_key": "direct_make",
                        "plan_title": "现有食材直接做",
                        "recipe_ids": [rec.id],
                        "extra_ingredients_needed": [],
                        "estimated_total_minutes": 15,
                        "pairing_reason": "测试方案一",
                    },
                    {
                        "plan_key": "add_few",
                        "plan_title": "少补料",
                        "recipe_ids": [rec.id],
                        "extra_ingredients_needed": [],
                        "estimated_total_minutes": 20,
                        "pairing_reason": "测试方案二",
                    },
                    {
                        "plan_key": "creative",
                        "plan_title": "换口味",
                        "recipe_ids": [rec.id],
                        "extra_ingredients_needed": [],
                        "estimated_total_minutes": 20,
                        "pairing_reason": "测试方案三",
                    },
                ]
            },
            {"tokens_input": 100, "tokens_output": 80, "estimated_cost_fen": 0.03},
            False,
        )

    ing_ids = [i.id for i in ings]
    with patch("app.api.v1.meals.ai_client.chat_json", new=AsyncMock(side_effect=_fake_llm)):
        # Call 1 (servings=1): deducts 1 -> remaining 2
        r1 = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 1},
            headers=headers,
        )
        assert r1.status_code == 200
        assert r1.json()["data"]["cache_hit"] is False
        assert r1.json()["data"]["quota_remaining"] == 2

        # Identical call hits cache -> remaining still 2!
        r1_cached = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 1},
            headers=headers,
        )
        assert r1_cached.status_code == 200
        assert r1_cached.json()["data"]["cache_hit"] is True
        assert r1_cached.json()["data"]["quota_remaining"] == 2

        # Call 2 & 3 with distinct servings bypass cache and exhaust quota (3/3)
        r2 = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 2},
            headers=headers,
        )
        assert r2.json()["data"]["quota_remaining"] == 1

        r3 = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 3},
            headers=headers,
        )
        assert r3.json()["data"]["quota_remaining"] == 0

        # Call 4 returns 42901
        r4 = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 4},
            headers=headers,
        )
        assert r4.status_code == 429
        assert r4.json()["code"] == 42901

        # Rule-only mode still works even after AI quota is exhausted!
        r_rule = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 4, "use_rule_only": True},
            headers=headers,
        )
        assert r_rule.status_code == 200
        assert len(r_rule.json()["data"]["plans"]) == 3
