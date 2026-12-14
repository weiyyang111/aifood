"""Concise Strict-JSON prompt templates for L2 orchestration and L3 RAG Q&A."""

from __future__ import annotations

import json


def build_meal_plan_messages(
    candidate_payload: list[dict],
    *,
    servings: int,
    max_minutes: int | None,
    stove_count: int,
) -> list[dict[str, str]]:
    system = (
        "你是微信小程序「食有方」的主厨编排助手。你必须严格输出合法 JSON（不要 markdown 代码块或多余解释）。\n"
        "重要约束：\n"
        "1. 只能从候选菜谱列表的 recipe_id 中选择，严禁编造不存在的 recipe_id；\n"
        "2. 输出 3 套方案：plan_key 分别为 direct_make（必须全部选 missing_ingredients 为空的菜）、"
        "add_few（最多补1-2样常见食材）、creative（换个口味创意组合）；\n"
        "3. 每套方案包含 plan_key, plan_title, recipe_ids(1-3个整数), "
        "extra_ingredients_needed([{name, reason}]), estimated_total_minutes(整数), pairing_reason。\n"
        "4. 尽量简短思考并直接输出精简 JSON，pairing_reason 控制在 35 字以内。"
    )
    user = json.dumps(
        {
            "servings": servings,
            "max_minutes": max_minutes,
            "stove_count": stove_count,
            "candidates": candidate_payload,
        },
        ensure_ascii=False,
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_schedule_messages(
    recipes_payload: list[dict],
    *,
    stove_count: int,
    has_rice_cooker: bool,
    cook_rice: bool,
) -> list[dict[str, str]]:
    system = (
        "你是「食有方」并行厨房动线调度助手。请严格输出合法 JSON，包含 timeline_steps 数组。\n"
        "每步字段：step_id, start_min, end_min, station(仅限 prep|stove_1|stove_2|rice_cooker|steamer), "
        "recipe_id, recipe_title, instruction, duration_sec, need_timer(bool)。\n"
        "若 stove_count <= 1 严禁出现 stove_2；同一工位禁止时间重叠；同一道菜步骤顺序不得颠倒。"
        "请尽量简短思考并直接输出精简 JSON，instruction 保持在 30 字以内。"
    )
    user = json.dumps(
        {
            "stove_count": stove_count,
            "has_rice_cooker": has_rice_cooker,
            "cook_rice": cook_rice,
            "recipes": recipes_payload,
        },
        ensure_ascii=False,
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_rag_qa_messages(question: str, context_snippets: list[dict]) -> list[dict[str, str]]:
    system = (
        "你是「食有方」AI 私厨科学顾问小方。请结合提供的已审校厨房科学依据给出简洁、可操作的建议。"
        "严禁做出医疗治病、降糖处方等违规承诺；末尾无需加免责声明（前端统一展示）。"
        "输出合法 JSON：{\"answer_title\": \"...\", \"answer_markdown\": \"...\"}。"
    )
    user = json.dumps(
        {"question": question, "evidence": context_snippets},
        ensure_ascii=False,
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
