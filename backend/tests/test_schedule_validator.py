"""Tests for deterministic parallel cooking scheduler & conflict repair validator."""

from __future__ import annotations

import pytest
from sqlalchemy import select

import app.core.database as db_mod
from app.models.knowledge import Recipe
from app.services.rule_engine.schedule_validator import (
    build_parallel_schedule,
    validate_and_repair_timeline,
)


def _assert_zero_station_overlap(steps: list[dict]) -> None:
    by_station: dict[str, list[dict]] = {}
    by_recipe: dict[int, list[dict]] = {}
    for st in steps:
        by_station.setdefault(st["station"], []).append(st)
        if st["recipe_id"] > 0:
            by_recipe.setdefault(st["recipe_id"], []).append(st)

    for station, items in by_station.items():
        items_sorted = sorted(items, key=lambda x: (x["start_min"], x["step_id"]))
        for prev, nxt in zip(items_sorted, items_sorted[1:]):
            assert nxt["start_min"] >= prev["end_min"], f"Station overlap on {station}: {prev} vs {nxt}"

    for rid, items in by_recipe.items():
        items_sorted = sorted(items, key=lambda x: x["step_id"])
        for prev, nxt in zip(items_sorted, items_sorted[1:]):
            assert nxt["start_min"] >= prev["end_min"], f"Recipe {rid} step order broken: {prev} vs {nxt}"


@pytest.mark.asyncio
async def test_single_and_dual_stove_parallel_schedules(seeded_test_db: str) -> None:
    """Dual stove saves time with zero overlap; single stove never emits stove_2."""
    async with db_mod.AsyncSessionLocal() as session:
        recipes = list((await session.scalars(select(Recipe).limit(3))).all())
        assert len(recipes) == 3

    dual = build_parallel_schedule(recipes, stove_count=2, has_rice_cooker=True, cook_rice=True)
    assert dual["saved_minutes"] > 0
    assert dual["parallel_total_minutes"] < dual["serial_total_minutes"]
    assert "rice_cooker" in dual["stations_used"]
    _assert_zero_station_overlap(dual["timeline_steps"])

    single = build_parallel_schedule(recipes, stove_count=1, has_rice_cooker=False, cook_rice=False)
    assert "stove_2" not in single["stations_used"]
    assert all(st["station"] != "stove_2" for st in single["timeline_steps"])
    _assert_zero_station_overlap(single["timeline_steps"])


def test_repair_conflicting_llm_timeline() -> None:
    """Validator repairs overlapping stove_1 tasks and strips illegal stove_2 in single-stove mode."""
    broken_steps = [
        {
            "step_id": 1,
            "start_min": 0,
            "end_min": 5,
            "station": "prep",
            "recipe_id": 101,
            "recipe_title": "菜A",
            "instruction": "洗切菜A",
            "need_timer": False,
        },
        {
            "step_id": 2,
            "start_min": 3,
            "end_min": 10,
            "station": "stove_1",
            "recipe_id": 101,
            "recipe_title": "菜A",
            "instruction": "炒菜A（与备菜重叠且应等待step1）",
            "need_timer": False,
        },
        {
            "step_id": 3,
            "start_min": 4,
            "end_min": 12,
            "station": "stove_2",
            "recipe_id": 102,
            "recipe_title": "菜B",
            "instruction": "非法单灶出现stove_2且时间冲突",
            "need_timer": True,
        },
    ]

    repaired = validate_and_repair_timeline(broken_steps, stove_count=1)
    assert all(s["station"] != "stove_2" for s in repaired["timeline_steps"])
    _assert_zero_station_overlap(repaired["timeline_steps"])
    # Recipe 101 step 2 must wait until step 1 finishes at min 5
    r101_steps = [s for s in repaired["timeline_steps"] if s["recipe_id"] == 101]
    assert r101_steps[1]["start_min"] >= r101_steps[0]["end_min"]
